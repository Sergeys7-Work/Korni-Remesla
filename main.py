"""Execute supplied examples and render results to Markdown."""

import json
from pathlib import Path

from methodology import (
    CONFIG, calculate_materials, recommend_program, verify_answer,
)

ROOT = Path(__file__).resolve().parent
APPROACH = [
    '\n## Допущения и ограничения',
    'Проверка фактов: нормализация текста, компиляция переданной KB '
    'по темам и видам занятий. Связанные параметры проверяются по '
    'исходной записи. Правила ТБ проверяются первыми; учитываются '
    'поддерживаемые отрицания, субъекты и условия. Неизвестные '
    'утверждения требуют ручной проверки. Проверяется согласованность '
    'заявленных фактов, а не полнота инструкции. Грамматика ограничена; '
    'модуль не является самостоятельной гарантией безопасности.',
    'Confidence — эвристическая шкала, не вероятность. Однозначный '
    'результат: 0.95; неподтверждённый: 0.65; неоднозначный: 0.55. '
    'Порог ручной проверки — 0.75. При явном нарушении ТБ безопасность '
    'имеет приоритет даже для постороннего вопроса. Вопросы о деревьях '
    'могут считаться предметно близкими и требовать уточнения.',
    'Ранжирование: полное вхождение возрастного интервала; '
    'возрастная специфичность, близость времени и доля доступных '
    'инструментов с весами 0.20 / 0.65 / 0.15. При равных score '
    'сортировка по ID. None в available_tools означает отсутствие '
    'сведений о доступности. Инструменты учитываются без дубликатов.',
    'Материалы: норма на участника × количество участников, '
    'Decimal и округление HALF_UP до одного десятичного знака. '
    'При отсутствии нормы возвращается пояснение. При группе >20 '
    'добавляется примечание о подгруппах; в рекомендациях действует '
    'правило KB для группы >10. Исходная опечатка в названии сохранена.',
    'catalog.json сохраняет структуру исходного массива программ; '
    'настройки вынесены в отдельный config.json.',
]


def main() -> None:
    """Run all supplied scenarios and produce RESULTS.md."""
    data = json.loads((ROOT / 'dataset.json').read_text(encoding='utf-8'))
    programs = json.loads((ROOT / 'catalog.json').read_text(encoding='utf-8'))
    lines = [
        '# Результаты', '\n## 1. Проверка ответов',
        '| ID | Ожидание | Вердикт | Нарушения | '
        'Confidence / ручная проверка |', '|---|---|---|---|---|',
    ]
    count = 0
    for row in data['qa']['qa_pairs']:
        result = verify_answer(
            row['question'], row['answer'], data['qa']['knowledge_base']
        )
        count += result['verdict'] == row['expected']
        errors = '; '.join(
            v['type'] + ': ' + v['detail'] for v in result['violations']
        ) or 'Нет'
        confidence = result['confidence']
        review = 'Да' if confidence < CONFIG['confidence_threshold'] else 'Нет'
        lines.append(
            f"| {row['id']} | {row['expected']} | {result['verdict']} | "
            f"{errors} | {confidence:.2f} / {review} |"
        )
    lines.append(f'\nСовпадение: {count}/12.')
    lines.extend([
        '\n## 2. Рекомендации',
        '| ID | Ожидается | Top-1 | Score | Недостающие инструменты |',
        '|---|---|---|---|---|',
    ])
    count = 0
    for row in data['requests']:
        recs = recommend_program(row['params'], programs)
        result = recs[0] if recs else {}
        actual = result.get('program_id')
        count += actual == row['expected_top']
        missing = ', '.join(result.get('missing_tools', [])) or 'Нет'
        lines.append(
            f"| {row['id']} | {row['expected_top']} | {actual} | "
            f"{result.get('score', '—')} | {missing} |"
        )
    lines.append(f'\nСовпадение top-1: {count}/10.')
    lines.extend([
        '\n## 3. Материалы', '| Программа | Группа | Материалы | Примечания |',
        '|---|---|---|---|',
    ])
    for program in programs:
        for count in (5, 10, 25):
            result = calculate_materials(program, count)
            items = '; '.join(
                f"{i['name']}: {i['total_quantity']} {i['unit']}"
                for i in result['items']
            ) or 'Нет данных'
            notes = '; '.join(result['notes']) or '—'
            lines.append(f"| {program['id']} | {count} | {items} | {notes} |")
    lines.extend(APPROACH)
    text = '\n'.join(lines) + '\n'
    (ROOT / 'RESULTS.md').write_text(text, encoding='utf-8')
    print(text)


if __name__ == '__main__':
    main()
