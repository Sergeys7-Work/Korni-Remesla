"""Deterministic fact checks, programme ranking and material calculations."""

import json
import math
import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext
from pathlib import Path
from typing import Any

from fact_check import normalize, verify

CONFIG = json.loads(
    Path(__file__).with_name('config.json').read_text(encoding='utf-8')
)


def verify_answer(
    question: str, answer: str, knowledge_base: list[dict[str, Any]]
) -> dict[str, Any]:
    """Verify each assertion against the supplied, topic-scoped KB."""
    return verify(question, answer, knowledge_base, CONFIG['confidence'])


def parse_age(value: Any) -> tuple[int, int]:
    """Read an integer age or interval with optional Russian suffix."""
    if isinstance(value, bool):
        raise ValueError('Некорректный возраст')
    if isinstance(value, int):
        lo = hi = value
    elif isinstance(value, str):
        m = re.fullmatch(
            r'\s*(\d+)\s*(?:[-–—]\s*(\d+)\s*)?(?:лет)?\s*', value.casefold()
        )
        if not m:
            raise ValueError('Некорректный формат возраста')
        lo = int(m[1])
        hi = int(m[2] or m[1])
    else:
        raise ValueError('Некорректный возраст')
    if lo < 0 or lo > hi:
        raise ValueError('Некорректный диапазон возраста')
    return lo, hi


def recommend_program(
    params: dict[str, Any], programs: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Rank age-eligible programmes by duration, age specificity and tools."""
    lo, hi = parse_age(params['age'])
    raw_duration = params.get('duration_minutes')
    try:
        duration = float(raw_duration)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError('Некорректная продолжительность') from exc
    if (isinstance(raw_duration, bool)
            or not math.isfinite(duration) or duration <= 0):
        raise ValueError('Продолжительность должна быть положительной')
    count = params.get('participants_count')
    if count is not None and (isinstance(count, bool)
                              or not isinstance(count, int) or count <= 0):
        raise ValueError('Некорректное количество участников')
    tools = params.get('available_tools')
    if tools is not None and (not isinstance(tools, list)
                              or not all(isinstance(t, str) for t in tools)):
        raise ValueError('Инструменты должны быть списком строк')
    available = {normalize(v) for v in (tools or [])}
    weights = CONFIG['weights']
    recommendations = []
    for program in programs:
        pmin, pmax = program['age_min'], program['age_max']
        program_duration = program['duration_minutes']
        if (isinstance(program_duration, bool)
                or not isinstance(program_duration, (int, float))
                or not math.isfinite(program_duration)
                or program_duration <= 0):
            continue
        if lo < pmin or hi > pmax:
            continue
        required_by_key = {}
        for tool in program.get('required_tools') or []:
            required_by_key.setdefault(normalize(tool), tool)
        required = list(required_by_key.values())
        missing = [
            tool for tool in required if normalize(tool) not in available
        ]
        age_score = (hi - lo + 1) / (pmax - pmin + 1)
        duration_score = max(
            0.0, 1 - abs(program['duration_minutes'] - duration) / duration
        )
        tools_score = ((len(required) - len(missing)) / len(required)
                       if required else 1.0)
        score = (weights['age'] * age_score
                 + weights['duration'] * duration_score
                 + weights['tools'] * tools_score)
        reasons = [
            f'Возраст {lo}–{hi} полностью входит в {pmin}–{pmax}',
            f'Продолжительность {program["duration_minutes"]} мин, '
            f'запрошено {duration:g}',
            f'Доступно {len(required) - len(missing)} из {len(required)} '
            'инструментов',
        ]
        if (count or 0) > CONFIG['large_group']:
            reasons.append('Большая группа: разделить на подгруппы')
        if (count or 0) > CONFIG['supervision_group']:
            reasons.append('По правилам базы: подгруппы и '
                           'индивидуальный контроль')
        recommendations.append({
            'program_id': program['id'],
            'score': round(score, CONFIG['score_round_digits']),
            'reasons': reasons, 'missing_tools': missing,
        })
    return sorted(recommendations,
                  key=lambda item: (-item['score'], item['program_id']))


def calculate_materials(
    program: dict[str, Any], participants_count: int
) -> dict[str, Any]:
    """Scale material quantities without inventing missing rates."""
    if (isinstance(participants_count, bool)
            or not isinstance(participants_count, int)
            or participants_count <= 0):
        raise ValueError('Количество участников — положительное целое число')
    items = []
    notes = []
    materials = program.get('materials_calc')
    if not materials:
        notes.append('Нет данных о расходе материалов')
    for material in materials or []:
        try:
            per = Decimal(str(material['per_person']))
        except InvalidOperation as exc:
            raise ValueError('Некорректная норма расхода') from exc
        if not per.is_finite() or per < 0:
            raise ValueError('Некорректная норма расхода')
        digits = CONFIG['material_round_digits']
        with localcontext() as ctx:
            ctx.prec = max(28, len(per.as_tuple().digits)
                           + len(str(participants_count)) + digits + 3,
                           per.adjusted() + len(str(participants_count))
                           + digits + 3)
            total = (per * participants_count).quantize(
                Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP
            )
        name = material['name']
        if 'опечатка' in name:
            notes.append('Название из справочника сохранено '
                         f'без исправления: {name}')
        quantity = (int(total) if total == total.to_integral_value()
                    and abs(total) >= 2**53 else float(total))
        items.append({
            'name': name, 'quantity_per_person': float(per),
            'total_quantity': quantity, 'unit': material['unit'],
        })
    if participants_count > CONFIG['large_group']:
        notes.append('Разделить большую группу на подгруппы')
    return {'items': items, 'notes': notes}
