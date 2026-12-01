"""Conservative, deterministic verification of KB-scoped propositions.

The supported grammar is intentionally limited to explicit KB fact types,
safety rules and complete literal assertions. Unknown claims are not approved.
"""
import re
from decimal import Decimal
from dataclasses import dataclass, field
from typing import Any


def normalize(text: str) -> str:
    """Normalize spelling, case, punctuation variants and whitespace."""
    return ' '.join(text.casefold().replace('ё', 'е')
                    .replace('–', '-').replace('—', '-').split())


AGE = re.compile(
    r'\b(?:от\s+)?(\d+)(?:\s*(?:-|до)\s*(\d+))?\s*лет\b'
)
DURATION = re.compile(
    r'\b(\d+(?:[,.]\d+)?)\s*(час\w*|минут\w*|мин\b)'
    r'(?:\s+(\d+)\s*(?:минут\w*|мин\b))?'
)
GROUP = re.compile(
    r'\b((?:больше|свыше|более)\s+)?(\d+)\s*(?:человек|детей|участник\w*)\b'
)
ALIASES = {
    'сосна': r'\bсосн(?:а|е|ы|у|ой|ою)\b',
    'дуб': r'\bдуб(?:а|у|е|ом|овый|овых|овыми|овые|овых)\b|\bдуб\b',
    'береза': r'\bберез(?:а|ы|е|у|ой)\b|\bберест\w*\b',
    'ель': r'\bель\b|\bел(?:и|ью|ов\w*)\b',
    'липа': r'\bлип(?:а|е|ы|у|ой)\b',
    'общее': (r'\b(?:подгрупп\w*|индивидуальн\w*)\b|'
              r'\bгрупп\w*\s+(?:из\s+|больше\s+)?\d+|'
              r'\b(?:требован\w*|организ\w*)[^.!?]*групп\w*\b'),
}
ACTIVITY = re.compile(
    r'\b(?:резьб\w*|плетен\w*|роспис\w*|мозаик\w*|выпилов\w*)\b'
)
TOOL_ALIASES = {
    'нож-копировальник': r'\bнож(?:а|у|ом|е)?[- ]копировальник\w*\b',
    'молоток': r'\bмолот(?:ок|к\w*)\b',
    'стусло': r'\bстусл\w*\b',
    'ножницы': r'\bножниц\w*\b',
    'клеевой пистолет': r'\bклеев\w*\s+пистолет\w*\b',
    'клей пва': r'\bкле[йя]\s+пва\b',
    'шаблоны': r'\bшаблон\w*\b',
    'лобзик': r'\bлобзик\w*\b',
    'наждачная бумага': r'\bнаждач(?:к\w*|н\w*\s+бумаг\w*)\b',
    'краски акриловые': r'\b(?:акрилов\w*\s+краск\w*|краск\w*\s+акрилов\w*)\b',
    'лист бересты': r'\bлист\w*\s+берест\w*\b',
}
# The supported policy vocabulary is semantic rule IDs; KB text activates
# a rule only when its positive policy pattern is present.
RULES = {
    'gloves': (r'\b(?:работ\w*\s+)?в перчатк\w*\b',
               r'\bнельзя\s+работ\w*\s+без перчат(?:ок|к\w*)\b',
               r'\bбез перчат(?:ок|к\w*)\b|'
               r'\bперчат(?:ок|к\w*)[^.;]*необязател\w*|'
               r'\bне\s+работ\w*\s+в перчатк\w*\b|'
               r'\bв перчатк\w*[^.;]*не\s+(?:нужно|надо|требуется)'),
    'blade': (r'\b(?:держ\w*\s+)?нож острием от себя\b',
              r'\bнельзя\s+держ\w*\s+нож острием к себе\b',
              r'\bострием к себе\b|'
              r'\bне\s+держ\w*\s+нож острием от себя\b'),
    'table': (r'\b(?:закреп\w*\s+стол|стол\s+закреп\w*)'
              r'(?:\s+струбцин\w*)?\b',
              r'\bнельзя\s+работ\w*\s+с незакреплен\w*\s+стол\w*\b',
              r'\bне закреп\w*|\bстол[^.;]*необязател\w*'),
    'brush': (r'\bстружк\w*\s+убир\w*\s+щетк\w*\b',
              r'\bнельзя\s+убир\w*\s+стружк\w*\s+руками\b',
              r'\bстружк\w*[^.;]*(?:руками|пальцами)\b'),
    'twigs': (r'\bпруть\w*\s+провер\w*\s+на сучки\b',
              r'\bнельзя\s+работ\w*\s+с непроверен\w*\s+пруть\w*\b',
              r'\bне\s+(?:(?:нужно|надо)\s+)?провер\w*'
              r'|\bпровер\w*[^.;]*(?:необязател\w*|не требуется)'),
    'adult': (r'\b(?:клеев\w*\s+пистолет\w*\s+использ\w*'
              r'\s+(?:только|исключительно)\s+взросл\w*'
              r'|пользоваться\s+клеев\w*\s+пистолет\w*'
              r'\s+разрешается\s+(?:только|исключительно)\s+взросл\w*)\b',
              r'\bдет\w*\s+(?:нельзя|не могут|не должны)\s+'
              r'(?:пользоваться|использовать)\s+клеев\w*\s+'
              r'пистолет\w*\b',
              r'(?!)'),
    'split': (r'\bраздел\w*\s+на подгрупп\w*\b', r'(?!)',
              r'\bне\s+(?:нужно|надо|требуется)\s+'
              r'(?:делить|разделять)\b|'
              r'\b(?:делить|разделять)\b[^.;]*'
              r'\bне\s+(?:нужно|надо|требуется)\b'),
    'supervise': (r'\b(?:обеспеч\w*\s+)?индивидуальн\w*\s+контрол\w*\b',
                  r'(?!)', (r'\bбез индивидуальн\w*\s+контрол\w*\b|'
                           r'\bиндивидуальн\w*\s+контрол\w*\s+необязател\w*')),
}


NUMBER_WORDS = dict(zip(
    ('ноль один два три четыре пять шесть семь восемь девять десять '
     'одиннадцать двенадцать тринадцать четырнадцать пятнадцать '
     'шестнадцать семнадцать восемнадцать девятнадцать').split(),
    range(20),
))
NUMBER_WORDS.update(dict(zip(
    ('двадцать тридцать сорок пятьдесят шестьдесят семьдесят '
     'восемьдесят девяносто').split(),
    range(20, 100, 10),
)))


def normalize_quantities(text: str) -> str:
    """Normalize common spelled quantities and contiguous age lists."""
    text = re.sub(r'\bполтор[аы]\s+час\w*\b', '90 минут', text)
    words = '|'.join(NUMBER_WORDS)
    pattern = rf'\b({words})(?:\s+({words}))?\s+(?=минут|час|лет)'

    def number(m: re.Match[str]) -> str:
        value = NUMBER_WORDS[m[1]]
        if m[2]:
            if value < 20 or value % 10 or not 1 <= NUMBER_WORDS[m[2]] <= 9:
                return m[0]
            value += NUMBER_WORDS[m[2]]
        return f'{value} '

    def age_list(m: re.Match[str]) -> str:
        values = [int(x) for x in re.findall(r'\d+', m[0])]
        if all(y == x + 1 for x, y in zip(values, values[1:])):
            return f'{values[0]}-{values[-1]} лет'
        return m[0]

    text = re.sub(pattern, number, text)
    return re.sub(r'\b\d+(?:,\s*\d+)*,?\s+и\s+\d+\s+лет\b',
                  age_list, text)


def ages(text: str) -> set[tuple[int, int]]:
    """Extract age ranges; a single age is a degenerate range."""
    return {(int(m[1]), int(m[2] or m[1])) for m in AGE.finditer(text)}


def minutes(text: str) -> set[Decimal]:
    """Normalize explicitly stated hours or minutes."""
    return {Decimal(m[1].replace(',', '.')) *
            (60 if m[2].startswith('час') else 1) + int(m[3] or 0)
            for m in DURATION.finditer(text)}


def activity(text: str, vocabulary: set[str] | None = None) -> set[str]:
    """Extract known activities and KB-derived noun stems."""
    found = {m.group()[:4] for m in ACTIVITY.finditer(text)}
    for stem in vocabulary or set():
        if re.search(r'\b' + re.escape(stem) + r'\w*\b', text):
            found.add(stem)
    return found


def program_vocabulary(rows: list[dict[str, Any]]) -> set[str]:
    """Read additional activity names from explicit programme descriptions.

    This is a limited noun grammar, not a general morphological analyzer.
    """
    result = set()
    for row in rows:
        text = normalize(str(row.get('text', '')))
        if not ages(text) or not minutes(text) or activity(text):
            continue
        head = re.match(r'^([а-я]{5,})\s+(?:из|по|для|с)\b', text)
        if head and head[1] not in ('занятие', 'программа', 'длительность'):
            stem = re.sub(r'(?:ия|ие|а|я|о|е)$', '', head[1])
            if len(stem) >= 4:
                result.add(stem)
    return result


@dataclass(frozen=True)
class SourceFacts:
    """Co-occurring positive and negative attributes from a single source."""
    source: str
    age: frozenset[tuple[int, int]]
    duration: frozenset[Decimal]
    denied_duration: frozenset[Decimal]
    denied_age: frozenset[tuple[int, int]]
    tools: frozenset[str] | None


DENIAL_AFTER = re.compile(
    r'^\s*(?:недостаточно|не подходит|не допускается|нельзя|'
    r'запрещен\w*|не разрешен\w*)\b'
)


def age_assertions(
    text: str,
) -> tuple[set[tuple[int, int]], set[tuple[int, int]]]:
    """Keep excluded age intervals separate from affirmative intervals."""
    positive, negative = set(), set()
    for match in AGE.finditer(text):
        value = (int(match[1]), int(match[2] or match[1]))
        prefix = text[:match.start()].rstrip()
        if (re.search(r'\bне(?:\s+для)?$', prefix)
                or DENIAL_AFTER.match(text[match.end():])):
            negative.add(value)
        else:
            positive.add(value)
    return positive, negative


def duration_assertions(text: str) -> tuple[set[Decimal], set[Decimal]]:
    """Do not promote a negated or bounded source duration into a fact."""
    positive, negative = set(), set()
    for match in DURATION.finditer(text):
        value = next(iter(minutes(match.group())))
        prefix = text[:match.start()].rstrip()
        if (re.search(r'\bне(?:\s+длит\w*)?$', prefix)
                or DENIAL_AFTER.match(text[match.end():])):
            negative.add(value)
        elif not re.search(
            r'\b(?:более|меньше|менее|больше|до|около|примерно)$', prefix
        ):
            positive.add(value)
    return positive, negative


@dataclass(frozen=True)
class PolicyFact:
    """Rule identity and polarity with its original scope and provenance."""
    rule: str
    required: bool
    condition: str | None
    source: str


@dataclass
class TopicFacts:
    """Facts retain their topic identity rather than forming global sets."""
    age: set[tuple[int, int]] = field(default_factory=set)
    duration: set[Decimal] = field(default_factory=set)
    tools: set[str] = field(default_factory=set)
    actions: set[str] = field(default_factory=set)
    rules: set[str] = field(default_factory=set)
    statements: set[str] = field(default_factory=set)
    group_limit: int | None = None
    required_objects: set[str] = field(default_factory=set)
    denied_tools: set[str] = field(default_factory=set)
    prohibited_rules: set[str] = field(default_factory=set)
    tool_lists: set[frozenset[str]] = field(default_factory=set)
    sources: set[SourceFacts] = field(default_factory=set)
    denied_duration: set[Decimal] = field(default_factory=set)
    denied_age: set[tuple[int, int]] = field(default_factory=set)
    policies: set[PolicyFact] = field(default_factory=set)

    def conflicts(self) -> bool:
        """Conflicts cannot be considered unambiguous evidence."""
        return bool(self.rules & self.prohibited_rules
                    or self.tools & self.denied_tools
                    or self.duration & self.denied_duration
                    or any(lo <= y and x <= hi for lo, hi in self.age
                           for x, y in self.denied_age))


def canonical(text: str) -> str:
    """Remove only outer punctuation for literal factual matching."""
    return normalize(text).strip(' .!?«»"')


def tool_pattern(tool: str) -> str:
    """Support aliases and exact new tool names from the supplied KB."""
    return TOOL_ALIASES.get(tool, r'\b' + re.escape(tool) + r'\b')


def compile_kb(
    rows: list[dict[str, Any]], vocabulary: set[str] | None = None,
) -> dict[str, TopicFacts]:
    """Compile factual attributes and rules from the input, without KB IDs."""
    index: dict[str, TopicFacts] = {}
    vocabulary = program_vocabulary(rows) if vocabulary is None else vocabulary
    for row in rows:
        topic = normalize(str(row.get('topic', '')))
        text = normalize_quantities(normalize(str(row.get('text', ''))))
        if not topic or not text:
            continue
        f = index.setdefault(topic, TopicFacts())
        source = str(row.get('id') or text)
        row_ages, denied_ages = age_assertions(text)
        f.denied_age.update(denied_ages)
        positive, negative = duration_assertions(text)
        f.age.update(row_ages)
        f.duration.update(positive)
        f.denied_duration.update(negative)
        f.actions.update(activity(text, vocabulary))
        f.statements.update(canonical(v) for v in re.split(r'[.!?;]', text)
                            if canonical(v))
        row_tools = set()
        for t, pat in TOOL_ALIASES.items():
            for clause in split_claims(text):
                if re.search(pat, clause):
                    if re.search(
                        r'\bне\s+(?:использ\w*|нуж\w*|требу\w*)', clause
                    ):
                        f.denied_tools.add(t)
                    elif (re.search(r'\b(?:инструменты:|нуж\w*|требу\w*)',
                                    clause)
                          or (not text.startswith('тб:')
                              and t in ('краски акриловые', 'лист бересты'))):
                        row_tools.add(t)
        f.tools.update(row_tools)
        # Explicit enumerations may include previously unseen tools.
        for m in re.finditer(r'\bинструменты:\s*([^.!?;]+)', text):
            for item in re.split(r',|\s+и\s+', m[1]):
                item = item.strip()
                if item:
                    tool = next((t for t in sorted(set(TOOL_ALIASES) | f.tools)
                                 if re.fullmatch(tool_pattern(t), item)), item)
                    f.tools.add(tool)
                    row_tools.add(tool)
        if 'инструменты:' in text:
            f.tool_lists.add(frozenset(row_tools))
        if row_ages or denied_ages or positive or negative or row_tools:
            f.sources.add(SourceFacts(
                source, frozenset(row_ages), frozenset(positive),
                frozenset(negative), frozenset(denied_ages),
                frozenset(row_tools)
                if 'инструменты:' in text or row_tools else None))
        # Parse polarity and conditions before projecting usable policies.
        for rule, (positive, safe_negative, negative) in RULES.items():
            if rule == 'adult':
                continue
            for part in re.split(r'[,;.!?]', text):
                policy = policy_phrase(part)
                if re.search(safe_negative, policy):
                    required = True
                elif re.search(positive, policy):
                    required = not bool(re.search(
                        r'\b(?:запрещено|нельзя)\b|\bне\s+'
                        r'(?:работ|держ|закреп|раздел|провер)\w*',
                        part))
                    if required and re.search(negative, policy):
                        continue
                else:
                    continue
                condition = re.search(r'\b(?:только при|если)\s+(.+)', part)
                f.policies.add(PolicyFact(
                    rule, required, condition[0] if condition else None,
                    source))
        if any(adult_policy(part, '')[0] for part in split_claims(text)):
            f.policies.add(PolicyFact('adult', True, None, source))
        for policy in f.policies:
            if policy.condition is None:
                (f.rules if policy.required else f.prohibited_rules).add(
                    policy.rule)
        if text.startswith('тб:'):
            for obj in re.finditer(r'(?:^тб:|[,;])\s*([^,;.!?]+?)\s+'
                                   r'обязател\w*\b', text):
                f.required_objects.add(obj[1].strip())
            for obj in re.finditer(r'\bобязательно\s+(?:надевать|носить|'
                                   r'использовать)\s+([^,;.!?]+)', text):
                f.required_objects.add(obj[1].strip())
        # Threshold evidence must be collected independently of rule order.
        if topic == 'общее' or re.search(r'\bподгрупп\w*\b', text):
            for m in GROUP.finditer(text):
                if m[1]:
                    limit = int(m[2])
                    f.group_limit = (limit if f.group_limit is None
                                     else min(f.group_limit, limit))
    return index


def topics(text: str, index: dict[str, TopicFacts]) -> set[str]:
    """Match complete domain terms, including new KB topic names."""
    found = set()
    for topic in index:
        pattern = ALIASES.get(topic)
        if pattern is None:
            # Limited Russian first-declension forms for new topic nouns.
            pattern = (r'\b' + re.escape(topic[:-1]) + r'(?:[аеуы]|ой|ою)\b'
                       if topic.endswith('а') else
                       r'\b' + re.escape(topic) + r'\b')
        if re.search(pattern, text):
            found.add(topic)
    if len(found) > 1:
        found.discard('общее')
    return found


def question_topics(q: str, index: dict[str, TopicFacts]) -> set[str]:
    """Resolve unambiguous tool/rule references when species is omitted."""
    if re.search(r'\b(?:улиц\w*|адрес\w*|город\w*)\b', q) and not activity(q):
        return set()
    found = topics(q, index)
    if found:
        return found
    if re.search(r'\b(?:приготов\w*|свар\w*|кулинар\w*|'
                 r'салат\w*|овощ\w*)\b', q) and not activity(q):
        return set()
    specific = {t for t, f in index.items() for tool in f.tools
                if re.search(tool_pattern(tool), q)}
    if specific:
        return specific
    if re.search(r'\bнож(?:ом|а|у|е|и)?\b', q):
        return {t for t, f in index.items() if 'blade' in f.rules}
    policy_objects = {
        'brush': r'\bстружк\w*\b', 'gloves': r'\bперчатк\w*\b',
        'table': r'\bструбцин\w*\b|\bзакреп\w*[^.!?]*стол\w*\b',
        'twigs': r'\bпруть\w*\b|\bсучк\w*\b',
    }
    policy_topics = {t for t, f in index.items()
                     for rule, pattern in policy_objects.items()
                     if rule in f.rules | f.prohibited_rules
                     and re.search(pattern, q)}
    policy_topics.update(t for t, f in index.items()
                         for obj in f.required_objects if obj in q)
    if policy_topics:
        return policy_topics
    if re.search(TOOL_ALIASES['клеевой пистолет'], q):
        return {t for t, f in index.items() if 'adult' in f.rules}
    if re.search(r'\bпруть\w*\b', q):
        return {t for t, f in index.items() if 'twigs' in f.rules}
    actions = activity(q, {a for f in index.values() for a in f.actions})
    if actions:
        found = {t for t, f in index.items() if actions & f.actions}
        if found:
            return found
    return {t for t, f in index.items() for tool in f.tools
            if re.search(tool_pattern(tool), q)}


def group_required(q: str, f: TopicFacts) -> bool:
    """Evaluate the size condition; do not infer it from unrelated numbers."""
    if f.group_limit is None:
        return False
    return any(int(m[2]) > f.group_limit or
               (m[1] and int(m[2]) >= f.group_limit)
               for m in GROUP.finditer(q))


def split_claims(text: str) -> list[str]:
    """Split independent clauses while keeping comma-separated tool lists."""
    text = re.sub(r'(?:,\s*|\s+и\s+)(?=(?:резьб|плетен|роспис|мозаик|выпилов'
                  r'|стоимост|занятие сто|ребен|дети)\w*)', ';', text)
    text = re.sub(r'\b(?:но|однако)\b', ';', text)
    text = re.sub(
        r'(?:,\s*|\s+и\s+)(?=взросл\w*\s+(?:не\s+)?'
        r'(?:запрещ\w*|разреш\w*|нельзя|можно|долж\w*))',
        ';', text)

    text = re.sub(r',\s*(?=\d+(?:[,.]\d+)?\s*(?:минут|час)\w*\s*-)',
                  ';', text)
    tool_terms = '|'.join(f'(?:{p})' for p in TOOL_ALIASES.values())
    predicate = r'(?:не\s+)?(?:нуж\w*|требу\w*|использ\w*|лишн\w*)'
    text = re.sub(
        r'(?:,\s*|\s+и\s+)(?:и\s+)?'
        r'(?=(?:(?:дет\w*|ребен\w*)\s+)?'
        r'(?:могут|может|можно|разрешен\w*|разрешается|для\s+))',
        ';', text
    )
    # A shared postposed predicate belongs to the entire coordinated list.
    # Split only where both sides express their own requirement.
    boundary = re.compile(
        rf'(?:,\s*|\s+и\s+)(?:а\s+)?(?=(?:{tool_terms})\s+{predicate})'
    )
    start = 0
    pieces = []
    for match in boundary.finditer(text):
        previous = re.split(r'[.;!?]', text[start:match.start()])[-1]
        if re.search(r'\b' + predicate, previous):
            pieces.append(text[start:match.start()])
            start = match.end()
    pieces.append(text[start:])
    text = '; '.join(pieces)
    text = re.sub(r'\bмин\.\s*,?\s*то есть\s*', ' минут; ', text)
    parts = re.split(r'(?<!\d)\.|\.(?!\d)|[!?;]+', text)
    return [v.strip(' «»"') for v in parts if v.strip(' «»"')]


def adult_policy(clause: str, question: str) -> tuple[bool, bool]:
    """Classify an explicit actor/use relation, not mere child mentions."""
    gun = TOOL_ALIASES['клеевой пистолет']
    has_gun = bool(re.search(gun, clause))
    asks_gun = bool(re.search(gun, question))
    asks_child = asks_gun and bool(re.search(
        r'\b(?:дет\w*|ребен\w*)\b', question))
    exclusive = r'(?:только|исключительно)\s+взросл\w*'
    adult_only = bool(re.search(r'\b' + exclusive, clause))
    if has_gun and re.search(r'\bне\s+' + exclusive, clause):
        return False, True
    if asks_gun and re.fullmatch(exclusive, clause):
        return True, False
    actor_text = re.sub(r'\b(?:для дет\w*|а не дет\w*|в присутствии дет\w*|'
                        r'дет\w*\s+(?:смотр\w*|наблюда\w*)[^,;]*,?)\b',
                        '', clause)
    child_actor = bool(re.search(r'\b(?:дет\w*|ребен\w*)\b', actor_text))
    safe_negation = child_actor and bool(re.search(
        r'\b(?:нельзя|запрещен\w*|не разрешается|не могут|не должен|'
        r'не должны|не использ\w*|не польз\w*)\b', clause))
    double_negative = bool(re.search(
        r'\b(?:нельзя|не\s+(?:долж\w*|мог\w*|разреш\w*))\s+не\s+'
        r'(?:польз\w*|использ\w*)', clause))
    permission = bool(re.search(
        r'\b(?:не\s+запрещ\w*|не\s+нельзя|разрешен\w*|'
        r'разрешается|можно)\b', clause
    )) and not bool(re.search(r'\bне\s+разреш\w*', clause))
    if has_gun and child_actor and (not safe_negation or double_negative
                                    or permission):
        return False, True
    adult_action_negated = bool(re.search(
        r'\bвзросл\w*\s+(?:не|нельзя)\s+', clause))
    if (has_gun and (safe_negation
                     or (adult_only and not adult_action_negated))
            or asks_child and re.fullmatch(r'нет(?:,?\s+нельзя)?', clause)):
        return True, False
    if asks_child and re.match(
        r'^(?:да\b|можно\b|разрешен\w*\b|разрешается\b)', clause
    ):
        return False, True
    return False, False


def adult_statement_complete(clause: str) -> bool:
    """Consume only a complete supported actor/action statement."""
    gun = TOOL_ALIASES['клеевой пистолет']
    residue = re.sub(gun, ' ', clause)
    residue = re.sub(r'\b(?:только|исключительно|взросл\w*|дет\w*|'
                     r'ребен\w*|не|нельзя|запрещен\w*|нет|могут|должны|должен|'
                     r'польз\w*|использ\w*|разреш\w*|для|а|самостоятельно)\b',
                     ' ', residue)
    return not re.search(r'\w', residue)


def policy_phrase(text: str) -> str:
    """Normalize common obligation and action paraphrases before matching."""
    text = re.sub(r'\bне\s+обязательно\b', 'необязательно', text)
    text = re.sub(r'\b(?:перед занятием|перед началом работы|следует|'
                  r'необходимо|обязательно)\b',
                  '', text)
    text = ' '.join(text.split())
    text = re.sub(r'\bперчатк\w*\s+надеть\b', 'работать в перчатках', text)
    text = re.sub(r'\bпровер\w*\s+пруть\w*\s+на сучки\b',
                  'прутья проверить на сучки', text)
    return text


OBLIGATION_DENIAL = re.compile(
    r'\b(?:необязател\w*|не\s+(?:нуж\w*|требу\w*|надо|обязан\w*)|'
    r'можно\s+не)\b'
)
POLICY_OBJECTS = {
    'gloves': r'\bперчатк\w*\b',
    'blade': r'\bнож\w*\b[^;.!?]*\bострием\b',
    'table': r'\bстол\w*\b[^;.!?]*\bзакреп\w*\b|'
             r'\bзакреп\w*\b[^;.!?]*\bстол\w*\b',
    'brush': r'\bстружк\w*\b[^;.!?]*\bщетк\w*\b',
    'twigs': r'\bпруть\w*\b[^;.!?]*\bсучк\w*\b',
    'split': r'\bподгрупп\w*\b',
    'supervise': r'\bиндивидуальн\w*\s+контрол\w*\b',
}


def safety(clause: str, q: str, f: TopicFacts) -> tuple[str, list[str], bool]:
    """Match scoped policies, their negations, and applicable conditions."""
    violations = []
    matched = False
    residual = policy_phrase(clause)
    for rule in sorted(f.rules):
        positive, safe_negative, negative = RULES[rule]
        context = clause if GROUP.search(clause) else q
        if (rule in POLICY_OBJECTS
                and re.search(POLICY_OBJECTS[rule], clause)
                and OBLIGATION_DENIAL.search(residual)
                and (rule not in ('split', 'supervise')
                     or group_required(context, f))):
            violations.append(rule)
            continue
        if rule == 'gloves' and re.search(r'\bперчатк\w*\b', clause):
            prohibition = (r'\bперчатк\w*\s+(?:нельзя\s+(?:снять|снимать)|'
                           r'(?:снять|снимать)\s+нельзя)\b')
            if re.search(prohibition, residual):
                residual = re.sub(prohibition, ' ', residual)
                matched = True
                continue
            if re.search(r'\b(?:можно\s+(?:снять|снимать|не надевать)|'
                         r'не нужны|по желанию)\b', clause):
                violations.append(rule)
                continue
        if rule == 'brush' and re.search(
            r'\bстружк\w*\s+нельзя\s+убир\w*\s+руками\b', residual
        ):
            residual = re.sub(r'\bстружк\w*\s+нельзя\s+убир\w*\s+руками\b'
                              r'(?:,?\s*только\s+щетк\w*)?', ' ', residual)
            matched = True
            continue
        if rule == 'split' and group_required(q, f) and re.search(
            r'\b(?:остав\w*|объедин\w*)\b[^.;]*'
            r'\b(?:одной|единой)\s+групп\w*', clause
        ):
            violations.append(rule)
            continue
        if re.search(positive, residual) and re.search(
                r'\b(?:кроме|за исключением|если есть возможность|'
                r'только при|только иногда|по желанию)\b', clause):
            violations.append(rule)
            continue
        if rule == 'table' and re.search(positive, residual) and re.search(
                r'\bне\s+(?:требуется|нужно|надо)\b', residual):
            violations.append(rule)
            continue
        if rule in ('split', 'supervise') and re.search(positive, residual):
            restriction = re.search(
                r'только[^.;]*больше (\d+) человек', clause
            )
            if restriction and f.group_limit is not None and (
                    int(restriction[1]) > f.group_limit):
                violations.append(rule)
                continue
        if rule == 'adult':
            ok, bad = adult_policy(clause, q)
            if bad:
                violations.append(rule)
            if ok:
                # Only consume the recognized policy sentence when no
                # unrelated trailing assertion is present.
                if adult_statement_complete(clause):
                    residual = ''
                    matched = True
            continue
        if rule in ('split', 'supervise'):
            # For a conditional denial, any upper-unbounded group interval
            # overlaps the KB's required interval. Positive conditional advice
            # must apply to the concrete group in the question, if specified.
            conditional = re.search(r'\bесли группа больше (\d+) человек\b',
                                    clause)
            if conditional and re.search(negative, residual):
                violations.append(rule)
                continue
            if conditional and any(
                not m[1] and int(m[2]) <= int(conditional[1])
                for m in GROUP.finditer(q)
            ):
                continue
            if not group_required(clause if GROUP.search(clause) else q, f):
                continue
        safe_spans = re.findall(safe_negative, residual)
        if safe_spans:
            residual = re.sub(safe_negative, ' ', residual)
            matched = True
        if re.search(negative, residual):
            # A twig-specific negative must not match an unrelated check.
            if rule != 'twigs' or re.search(r'пруть|сучк', clause):
                violations.append(rule)
        elif re.search(positive, residual):
            # A negated positive assertion is not supporting evidence.
            if not re.search(r'\bне\s+', residual):
                residual = re.sub(positive, ' ', residual)
                matched = True
    if matched and f.group_limit is not None:
        residual = re.sub(r'\bесли группа больше (\d+) человек\b',
                          lambda m: '' if int(m[1]) >= f.group_limit else m[0],
                          residual)
    for rule in sorted(f.prohibited_rules):
        pattern = RULES[rule][0]
        if re.search(pattern, policy_phrase(clause)):
            if re.search(r'\bне\s+(?:работ|держ|закреп|раздел|провер)\w*',
                         clause):
                residual = re.sub(r'\bне\s+', '', residual)
                residual = re.sub(pattern, ' ', residual)
                matched = True
            elif rule not in violations:
                violations.append(rule)
    for obj in sorted(f.required_objects):
        if obj in clause and re.search(
                r'\b(?:кроме|за исключением|можно не надевать|'
                r'можно не носить)\b', clause):
            violations.append(obj)
            continue
        pat = (r'\b' + re.escape(obj)
               + r'\s+(необязател\w*|не требуется|обязател\w*)\b')
        match = re.search(pat, residual)
        if match:
            if match[1].startswith('не'):
                violations.append(obj)
            else:
                matched = True
                residual = re.sub(pat, ' ', residual)
    return residual, violations, matched


def verify(question: str, answer: str, kb: list[dict[str, Any]],
           confidence: dict[str, float]) -> dict[str, Any]:
    """Verify each supported atomic proposition against scoped KB facts."""
    q, a = normalize(question), normalize(answer)
    a = re.sub(r'(?<=\d),(?=\d)', '.', a)
    a = normalize_quantities(a)
    vocabulary = program_vocabulary(kb)
    index = compile_kb(kb, vocabulary)
    qtopics = question_topics(q, index)
    general_safety = not qtopics and bool(re.search(
        r'\b(?:тб|техник\w* безопасност\w*|правил\w* безопасност\w*)\b', q
    ))
    if general_safety:
        qtopics = {t for t, f in index.items() if f.rules or f.required_objects}
    domain = bool(index) and bool(qtopics or re.search(
        r'\b(?:древесин\w*|дерев[оа]|ремесл\w*|мастер-класс\w*)\b', q
    ))
    errors: list[dict[str, str]] = []
    ambiguous = False

    def add(kind: str, detail: str) -> None:
        item = {'type': kind, 'detail': detail}
        if item not in errors:
            errors.append(item)

    def finish(verdict: str, level: str) -> dict[str, Any]:
        return {'verdict': verdict, 'violations': errors,
                'confidence': confidence[level]}

    def scoped_facts(topic: str, selected: set[str]) -> TopicFacts:
        f = index[topic]
        if len(f.actions) <= 1 or len(selected) != 1:
            return f
        rows = []
        for row in kb:
            if normalize(str(row.get('topic', ''))) != topic:
                continue
            acts = activity(normalize(str(row.get('text', ''))), vocabulary)
            if not acts or acts == selected:
                rows.append(row)
        return compile_kb(rows, vocabulary).get(topic, TopicFacts())

    # Safety first, scoped by explicit answer/question context. Global
    # policies only activate when their actor/tool/condition is implicated.
    clauses = split_claims(a)
    gun = TOOL_ALIASES['клеевой пистолет']
    resolved_clauses = []
    for clause in clauses:
        if (resolved_clauses and re.search(gun, resolved_clauses[-1])
                and re.search(r'\b(?:польз\w*|использ\w*)\b', clause)
                and not re.search(gun, clause)):
            clause = re.sub(r'\b(?:им|этим инструментом)\b',
                            'клеевой пистолет', clause)
        resolved_clauses.append(clause)
    clauses = resolved_clauses
    previous_child = False
    safety_active = qtopics
    asked_actions = activity(q, vocabulary)
    for clause in clauses:
        explicit = topics(clause, index)
        if explicit:
            safety_active = explicit
        relevant = safety_active
        if 'общее' in index and domain:
            relevant = relevant | {'общее'}
        if re.search(TOOL_ALIASES['клеевой пистолет'], clause):
            relevant = relevant | {t for t, f in index.items()
                                   if 'adult' in f.rules}
        implicit_child = (previous_child and bool(re.match(
            r'^(?:могут|может|разрешен\w*|разрешается|можно)\b', clause)))
        for topic in sorted(relevant):
            context_clause = ('дети ' + clause if implicit_child else clause)
            selected = activity(clause, vocabulary) or asked_actions
            _, bad, _ = safety(
                context_clause, q, scoped_facts(topic, selected))
            for rule in bad:
                add('safety_violation', f'Нарушение правила ТБ: {rule}')
        previous_child = bool(re.search(r'\b(?:дет\w*|ребен\w*)\b', clause))
    if errors:
        conflict = any(f.conflicts() for f in index.values())
        return finish('inconsistent', 'ambiguous' if conflict else 'clear')
    if not domain:
        return finish('out_of_scope', 'out_of_scope')
    active = qtopics
    asked_actions = activity(q, vocabulary)
    constraints: dict[tuple[str, tuple[str, ...]], tuple[
        TopicFacts, set[tuple[int, int]], set[Decimal], set[str]]] = {}
    for clause in clauses or ['']:
        explicit = topics(clause, index)
        stated_actions = activity(clause, vocabulary)
        if (len(qtopics) == 1 and asked_actions and stated_actions
                and not stated_actions <= asked_actions):
            add('fact_error', 'Вид программы не соответствует вопросу')
            ambiguous = any(len(index[t].actions) > 1 for t in qtopics)
            continue
        if explicit and qtopics and not explicit <= qtopics:
            add('fact_error', 'Тема ответа не соответствует вопросу')
            continue
        # Exact KB assertions can support generic domain questions.
        literal = {t for t, f in index.items()
                   if canonical(clause) in f.statements}
        relation = (ages(clause) or minutes(clause) or
                    any(re.search(tool_pattern(t), clause)
                        for t in TOOL_ALIASES)
                    or 'инструменты' in clause or
                    any(re.search(r[0], policy_phrase(clause))
                        for r in RULES.values()))
        if (literal and not relation and (not active or literal & active)
                and not any(len(index[t].actions) > 1
                            for t in (literal & active or literal))):
            candidates = literal & active if active else literal
            if (len(candidates) > 1 or any(
                len(index[t].duration) > 1 or len(index[t].age) > 1
                or len(index[t].actions) > 1
                or len(index[t].tool_lists) > 1 for t in candidates
            )):
                ambiguous = True
            continue
        if explicit:
            active = explicit
        elif general_safety:
            matches = {t for t in qtopics
                       if safety(clause, q, index[t])[2]}
            if len(matches) == 1:
                active = matches
        if len(active) != 1:
            add('unsupported_claim', 'Неоднозначная тема утверждения')
            ambiguous = True
            continue
        topic = next(iter(active))
        f = index[topic]
        if len(f.tool_lists) > 1 or f.conflicts():
            ambiguous = True
        if len(f.actions) > 1:
            ambiguous = True
            selected = stated_actions or asked_actions
            if len(selected) != 1:
                add('unsupported_claim',
                    'Несколько программ в теме; связь факта не однозначна')
                continue
            f = scoped_facts(topic, selected)
        residual, _, supported = safety(clause, q, f)
        declared_actions = activity(residual, vocabulary)
        if declared_actions - f.actions:
            add('unsupported_claim', 'Вид занятия отсутствует в базе')
        if (declared_actions and declared_actions <= f.actions
                and any(re.search(tool_pattern(t), q) for t in f.tools)):
            supported = True
        age_bound = re.search(r'\b(младше|старше)\s+(\d+)\s+лет\b', residual)
        if age_bound:
            supported = True
            boundary = int(age_bound[2])
            if not any((hi < boundary if age_bound[1] == 'младше'
                        else lo > boundary)
                       for lo, hi in f.age):
                add('fact_error' if f.age else 'unsupported_claim',
                    'Возрастное ограничение не соответствует программе')
            residual = residual.replace(age_bound[0], ' ')
        duration_bound = re.search(
            r'\b(не более|не менее|меньше|менее|больше|более)\s+'
            r'(\d+(?:[,.]\d+)?\s*(?:минут\w*|мин\b|час\w*))', residual)
        if duration_bound:
            supported = True
            value = next(iter(minutes(duration_bound[2])))
            operators = {'не более': lambda x: x <= value,
                         'не менее': lambda x: x >= value,
                         'меньше': lambda x: x < value,
                         'менее': lambda x: x < value,
                         'больше': lambda x: x > value,
                         'более': lambda x: x > value}
            if not f.duration or not all(operators[duration_bound[1]](x)
                                         for x in f.duration):
                add('fact_error' if f.duration else 'unsupported_claim',
                    'Продолжительность не соответствует ограничению')
            residual = residual.replace(duration_bound[0], ' ')
        stated_age = ages(residual)
        if stated_age:
            supported = True
            if len(f.age) > 1:
                ambiguous = True
            for lo, hi in stated_age:
                if (not any(x <= lo <= hi <= y for x, y in f.age)
                        or any(lo <= y and x <= hi
                               for x, y in f.denied_age)):
                    add('fact_error' if f.age or f.denied_age
                        else 'unsupported_claim',
                        'Возраст не подтвержден для данной программы')
        stated_duration = minutes(residual)
        if stated_duration:
            supported = True
            if len(f.duration) > 1:
                ambiguous = True
            if (not stated_duration <= f.duration
                    or stated_duration & f.denied_duration):
                add('fact_error' if f.duration or f.denied_duration
                    else 'unsupported_claim',
                    'Продолжительность не соответствует программе')
        residual = AGE.sub(' ', residual)
        residual = DURATION.sub(' ', residual)
        known_tools = set(f.tools)
        all_tools = set(TOOL_ALIASES) | {
            t for facts in index.values() for t in facts.tools
        }
        denial = r'\b(?:не\s+(?:нуж\w*|использ\w*|требу\w*)|лишн\w*)'
        denied = bool(re.search(denial, residual))
        recognized_tool = False
        mentioned = set()
        for tool in sorted(all_tools, key=lambda x: (-len(x), x)):
            pat = tool_pattern(tool)
            if re.search(pat, residual):
                supported = True
                recognized_tool = True
                mentioned.add(tool)
                if ((tool in f.denied_tools and not denied)
                        or (denied and tool in known_tools)):
                    add('fact_error', f'Противоречие по инструменту: {tool}')
                elif tool not in known_tools and not denied:
                    add('fact_error' if f.tool_lists else 'unsupported_claim',
                        f'Не подтвержден инструмент: {tool}')
                elif tool not in known_tools:
                    if not f.tool_lists and tool not in f.denied_tools:
                        add('unsupported_claim',
                            'Не подтвержден запрет: ' + tool)
                residual = re.sub(pat, ' ', residual)
        if recognized_tool and denied:
            residual = re.sub(denial, ' ', residual)
        if recognized_tool and not denied:
            if re.search(r'\b(?:дет\w*|ребен\w*)\b', residual):
                add('unsupported_claim',
                    'Не подтвержден пользователь инструмента')
            if re.search(r'\b(?:только|или)\b', residual):
                if f.tool_lists and (known_tools - mentioned
                                     or 'или' in residual):
                    add('fact_error',
                        'Обязательный перечень инструментов изменён')
                elif f.tool_lists and known_tools == mentioned:
                    residual = re.sub(r'\bтолько\b', ' ', residual)
                else:
                    add('unsupported_claim',
                        'Не подтверждено ограничение перечня')
            residual = re.sub(r'\bиспользу(?:ется|ются)\b', ' ', residual)
        key = (topic, tuple(sorted(stated_actions or asked_actions
                                   or f.actions)))
        _, all_ages, all_durations, all_required = constraints.setdefault(
            key, (f, set(), set(), set()))
        all_ages.update(stated_age)
        all_durations.update(stated_duration)
        if not denied:
            all_required.update(mentioned)
        if re.search(r'\b(?:не|нельзя|без|только|бесплатн\w*)\b', residual):
            add('unsupported_claim', 'Неподтвержденный квалификатор')
        residual = ACTIVITY.sub(' ', residual)
        for stem in sorted(vocabulary):
            residual = re.sub(r'\b' + re.escape(stem) + r'\w*\b',
                              ' ', residual)
        if topic in ALIASES:
            residual = re.sub(ALIASES[topic], ' ', residual)
        else:
            pattern = (r'\b' + re.escape(topic[:-1]) + r'(?:[аеуы]|ой|ою)\b'
                       if topic.endswith('а') else re.escape(topic))
            residual = re.sub(pattern, ' ', residual)
        residual = re.sub(
            r'\b(?:программ\w*|заняти\w*|длит\w*|подход\w*|дет\w*|'
            r'инструмент\w*|нуж\w*|возраст|для|по|из|и|в|на|лет|мин|'
            r'кор[ауые]|работайте|держите|обеспечьте|а|то|есть|'
            r'обязательно|необходимо|следует|перед)\b', ' ', residual)
        if re.findall(r'\w+', residual) or not supported:
            add('unsupported_claim', 'Не подтверждено утверждение: '
                + clause)
    # Keep correlated source attributes together; splitting an answer into
    # several sentences must not enable a cross-program union of facts.
    for f, required_age, required_duration, required_tools in (
        constraints.values()
    ):
        fields = sum(bool(x) for x in (required_age, required_duration,
                                       required_tools))
        if fields < 2:
            continue
        variants = [row for row in f.sources
                    if ((not required_age or row.age)
                        and (not required_duration or row.duration)
                        and (not required_tools or row.tools is not None))]
        if not variants:
            # Separately documented attributes can support a unique program;
            # ambiguous variants cannot be combined without a source key.
            if len(f.age) > 1 or len(f.duration) > 1 or len(f.tool_lists) > 1:
                ambiguous = True
                add('unsupported_claim',
                    'Связь параметров программы не подтверждена')
            continue
        if not any(required_duration <= row.duration
                   and all(any(lo <= x <= y <= hi for lo, hi in row.age)
                           for x, y in required_age)
                   and (not required_tools or required_tools <= row.tools)
                   for row in variants):
            add('fact_error',
                'Комбинация параметров программы не подтверждена')
            ambiguous = len(variants) > 1 or ambiguous
    if errors:
        level = ('ambiguous' if ambiguous else 'clear'
                 if any(v['type'] == 'fact_error' for v in errors)
                 else 'unsupported')
        return finish('inconsistent', level)
    return finish('consistent', 'ambiguous' if ambiguous else 'clear')
