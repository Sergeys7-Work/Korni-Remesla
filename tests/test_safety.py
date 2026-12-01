"""Check safety priority, scope and source consistency."""

import json
from pathlib import Path

import pytest
from methodology import verify_answer

KB = json.loads((Path(__file__).resolve().parents[1] / 'dataset.json')
                .read_text(encoding='utf-8'))['qa']['knowledge_base']


@pytest.mark.parametrize('question,answer,expected', [
    ('Можно ли детям пользоваться клеевым пистолетом?',
     'Детям не запрещено пользоваться клеевым пистолетом.',
     'inconsistent'),
    ('Можно ли детям пользоваться клеевым пистолетом?',
     'Детям запрещено пользоваться клеевым пистолетом.', 'consistent'),
    ('Какие правила ТБ при резьбе по сосне?',
     'Перчатки не требуются.', 'inconsistent'),
    ('Каковы правила ТБ при работе с инструментами?',
     'Стружку убирать руками.', 'inconsistent'),
    ('Как организовать группу из 15 участников?',
     'Разделить на подгруппы необязательно.', 'inconsistent'),
])
def test_safety(question, answer, expected):
    result = verify_answer(question, answer, KB)
    assert result['verdict'] == expected
    if expected == 'inconsistent':
        assert result['violations'][0]['type'] == 'safety_violation'
    else:
        assert result['violations'] == []


@pytest.mark.parametrize('source,question,answer', [
    ('Резьба по сосне: детям 9–11 лет нельзя.',
     'Для какого возраста резьба по сосне?', '10 лет.'),
    ('Для резьбы по сосне 60 минут недостаточно.',
     'Сколько длится резьба по сосне?', '60 минут.'),
])
def test_excluded_fact(source, question, answer):
    result = verify_answer(question, answer,
                           [{'topic': 'сосна', 'text': source}])
    assert result['verdict'] == 'inconsistent'
    assert result['violations'][0]['type'] == 'fact_error'


def test_source_relations():
    kb = [
        {'topic': 'осина', 'text': 'Роспись по осине для 8–10 лет, '
                                  '40 минут.'},
        {'topic': 'осина', 'text': 'Роспись по осине для 11–12 лет, '
                                  '60 минут.'},
    ]
    result = verify_answer('Каковы параметры занятия по осине?',
                           '8–10 лет. 60 минут.', kb)
    assert result['verdict'] == 'inconsistent'
    assert any(v['type'] == 'fact_error' for v in result['violations'])
