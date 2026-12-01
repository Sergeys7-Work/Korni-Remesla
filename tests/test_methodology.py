"""Regression tests for supplied and additional edge cases."""

import json
from pathlib import Path

import pytest
from methodology import (
    calculate_materials, parse_age, recommend_program, verify_answer,
)

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / 'dataset.json').read_text(encoding='utf-8'))
PROGRAMS = json.loads((ROOT / 'catalog.json').read_text(encoding='utf-8'))
KB = DATA['qa']['knowledge_base']


@pytest.mark.parametrize('row', DATA['qa']['qa_pairs'])
def test_qa(row):
    result = verify_answer(row['question'], row['answer'], KB)
    assert result['verdict'] == row['expected']
    assert 0 <= result['confidence'] <= 1
    if row['id'] == 'Q4':
        assert result['violations'][0]['type'] == 'safety_violation'
    if row['id'] in ('Q10', 'Q11'):
        assert any(v['type'] == 'unsupported_claim'
                   for v in result['violations'])
    if row['expected'] == 'out_of_scope':
        assert result['violations'] == []


@pytest.mark.parametrize('row', DATA['requests'])
def test_top(row):
    results = recommend_program(row['params'], PROGRAMS)
    assert (results[0]['program_id'] if results else None) == (
        row['expected_top']
    )
    assert all(0 <= r['score'] <= 1 for r in results)
    scores = [r['score'] for r in results]
    assert scores == sorted(scores, reverse=True)


@pytest.mark.parametrize('value,expected', [
    (10, (10, 10)), ('9–11', (9, 11)), ('9-11лет', (9, 11)),
    ('7-12', (7, 12)), ('10 лет', (10, 10)),
])
def test_age(value, expected):
    assert parse_age(value) == expected


@pytest.mark.parametrize('value', [None, '12-7', 'неизвестно', -1, True])
def test_invalid_age(value):
    with pytest.raises(ValueError):
        parse_age(value)


@pytest.mark.parametrize('program', PROGRAMS)
@pytest.mark.parametrize('count', [5, 10, 25])
def test_materials(program, count):
    result = calculate_materials(program, count)
    expected = program['materials_calc'] or []
    assert len(result['items']) == len(expected)
    for item, material in zip(result['items'], expected):
        assert item['total_quantity'] == round(
            material['per_person'] * count, 1
        )
        assert item['name'] == material['name']
    if program['materials_calc'] is None:
        assert any('Нет данных' in s for s in result['notes'])
    if count > 20:
        assert any('подгруппы' in s for s in result['notes'])


@pytest.mark.parametrize('count', [0, -2])
def test_invalid_count(count):
    with pytest.raises(ValueError):
        calculate_materials(PROGRAMS[0], count)


def test_rounding():
    program = {'materials_calc': [
        {'name': 'Расход', 'per_person': 0.125, 'unit': 'кг'},
    ]}
    assert calculate_materials(program, 1)['items'][0]['total_quantity'] == 0.1
    assert calculate_materials(program, 2)['items'][0]['total_quantity'] == 0.3


def test_safety_negation():
    result = verify_answer(
        'Можно ли детям пользоваться клеевым пистолетом?',
        'Дети не могут пользоваться клеевым пистолетом самостоятельно, '
        'только взрослый.', KB,
    )
    assert not any(v['type'] == 'safety_violation'
                   for v in result['violations'])


def test_group_safety():
    result = verify_answer(
        'Что делать, если группа больше 10 человек?',
        'Не нужно делить группу на подгруппы.', KB,
    )
    assert result['verdict'] == 'inconsistent'
    assert result['violations'][0]['type'] == 'safety_violation'
