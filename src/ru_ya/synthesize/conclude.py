"""Assemble the reading. Meanings come only from matched rules; prose is checked against them."""

from __future__ import annotations

import copy
import logging
import re
from collections import Counter

from ru_ya.knowledge import translate as english
from ru_ya.knowledge.books import SCHOOLS
from ru_ya.knowledge.hadith import adab_for, assess_nature, narrations
from ru_ya.knowledge.rules import Rule
from ru_ya.knowledge.store import RuleStore
from ru_ya.knowledge.witness import independent_books
from ru_ya.llm.client import LLMClient, LLMError
from ru_ya.models.conclusion import (
    Citation,
    ConclusionPayload,
    ConditionResult,
    OverviewSentence,
    Strength,
    SymbolReading,
)
from ru_ya.models.dream import DreamParse, Questionnaire
from ru_ya.reason.match import Match

log = logging.getLogger(__name__)

MAX_APPLIES, MAX_GENERAL, MAX_OPEN = 4, 3, 2  # per school, so that no school crowds out another
MAX_EXAMPLES = 2  # answers given to one dreamer, all schools together
# Shown only when the dream itself meets the rule, never volunteered as "it could also mean".
_NOT_VOLUNTEERED = {"sexual", "slavery", "sectarian"}

GRAVE_ONLY = (
    "The meanings the books give for this are grave ones. They are folded below, and you can leave them closed. "
    "They are possibilities the authors recorded, not a prediction about you or anyone you know."
)
AGAINST_MOOD = (
    "A general meaning names no circumstances, and your dream felt good to you. Interpreters judge a dream by its "
    "circumstances, so take an unwelcome general meaning only as background."
)
ONE_DREAMER = (
    "An answer the interpreter gave one person about their own circumstances. Another person with the same dream "
    "could be told something else, so this is an example and not the meaning of your dream."
)
NOTHING_TO_TELL = (
    "Nothing the books say as a rule fits this dream. What is listed below are answers interpreters gave one "
    "particular person about a similar dream. They are examples, not a reading of yours."
)
ABSTAIN = (
    "None of the books Ru-ya holds say anything about this dream as you described it, "
    "so there is no reading to offer. Ru-ya does not fill the gap with a guess."
)


def conclude(
    *,
    parse: DreamParse,
    matches: list[Match],
    store: RuleStore,
    questionnaire: Questionnaire | None,
    client: LLMClient | None,
    notices: tuple[str, ...] = (),
    judged: bool = True,
) -> ConclusionPayload:
    readings = _readings(parse, matches, store, questionnaire)
    _add_english(readings, matches, store, client)
    shown = [c for r in readings for c in (*r.applies, *r.general)]
    nature = assess_nature(questionnaire, parse)
    adab = adab_for(questionnaire)
    used = dict.fromkeys([*(i.narration_id for i in nature.indicators), *adab.rule_ids])
    payload = ConclusionPayload(
        abstained=not shown,
        degraded=parse.degraded or not judged,
        message=None if shown else ABSTAIN,
        notices=list(notices),
        readings=readings,
        unmatched=_unmatched(parse, readings),
        nature=nature,
        adab=adab,
        narrations=[narrations()[n] for n in used],
        strength=_strength(parse, matches, readings, store, judged),
    )
    if shown:
        payload.overview = _overview(parse, readings, client)
        told = {i for s in payload.overview for i in s.rule_ids}
        cautioned = [c.rule_id for c in shown if c.caution and c.rule_id in told]
        if cautioned:
            payload.overview.append(OverviewSentence(text=AGAINST_MOOD, rule_ids=cautioned))
    return payload


def _readings(
    parse: DreamParse, matches: list[Match], store: RuleStore, questionnaire: Questionnaire | None
) -> list[SymbolReading]:
    pleasant = questionnaire is not None and questionnaire.waking_emotion in ("joy", "calm")
    out = []
    facts = {f.fact_id: f for f in parse.facts}
    for sym in sorted(parse.symbols, key=lambda s: not s.central):
        mine = [m for m in matches if m.symbol == sym.symbol]
        groups = {"applies": [], "general": [], "open": []}
        for m in sorted(mine, key=lambda m: _rank(m, store)):
            if m.verdict != "applies" and (
                store.source(m.rule).one_dreamer or _NOT_VOLUNTEERED & set(m.rule.flags)
            ):
                continue
            if m.verdict in groups:
                groups[m.verdict].append(m)
        # "It would apply if" helps only when part of the rule already fits.
        groups["open"] = [m for m in groups["open"] if m.met]
        if not any(groups.values()):
            continue
        counted = {k: [m.rule for m in v if not store.source(m.rule).one_dreamer] for k, v in groups.items()}
        backing = counted["applies"] or counted["general"]
        out.append(
            SymbolReading(
                symbol=sym.symbol,
                user_quote=sym.quote,
                central=sym.central,
                applies=[_cite(m, facts, store) for m in _per_school(groups["applies"], MAX_APPLIES, store)],
                general=[
                    _cite(m, facts, store, pleasant=pleasant)
                    for m in _per_school(groups["general"], MAX_GENERAL, store)
                ],
                open=[_cite(m, facts, store) for m in _per_school(groups["open"], MAX_OPEN, store)],
                independent_sources=independent_books(backing) if backing else 0,
                agreement=_agreement(backing),
            )
        )
    return out


def _add_english(
    readings: list[SymbolReading], matches: list[Match], store: RuleStore, client: LLMClient | None
) -> None:
    """Translate what is about to be shown and has no English yet. Only text of the books is sent, never the dream."""
    missing = [c for r in readings for c in (*r.applies, *r.general, *r.open) if c.quote_en is None]
    if not missing or store.translations is None:
        return
    wanted = {c.rule_id for c in missing}
    rules = {m.rule.rule_id: m.rule for m in matches if m.rule.rule_id in wanted}
    if client is not None and client.enabled:
        english.translate(client, list(rules.values()), store.translations, workers=2)
    done = english.load(store.translations)
    for c in missing:
        # The card's quotation is tidied for display, so look up the book's own text.
        if text := done.get(english.key(rules[c.rule_id].quote)):
            c.quote_en, c.machine_translated = text, True


def _rank(match: Match, store: RuleStore) -> tuple[bool, int, int]:
    source = store.source(match.rule)
    return source.one_dreamer, source.tier, -match.met


def _per_school(matches: list[Match], limit: int, store: RuleStore) -> list[Match]:
    count: Counter[str] = Counter()
    out = []
    for m in _distinct(matches):
        source = store.source(m.rule)
        group = "one dreamer" if source.one_dreamer else source.school
        count[group] += 1
        if count[group] <= (MAX_EXAMPLES if source.one_dreamer else limit):
            out.append(m)
    return out


def _distinct(matches: list[Match]) -> list[Match]:
    """Drop repeats: the same copied passage giving the same symbol the same verdict."""
    seen, out = set(), []
    for m in matches:
        key = (m.rule.witness_id or m.rule.rule_id, m.rule.symbol, m.rule.polarity, len(m.rule.conditions))
        if key not in seen:
            seen.add(key)
            out.append(m)
    return out


def _agreement(rules: list[Rule]) -> str:
    if not rules:
        return "none"
    if {"good", "bad"} <= {r.polarity for r in rules}:
        return "differ"
    return "agree" if independent_books(rules) > 1 else "single"


_SPACED_STOP = re.compile(r"\s+([.،؛:؟])")  # a typing habit of the digital texts


def _cite(match: Match, facts: dict, store: RuleStore, *, pleasant: bool = False) -> Citation:
    rule, book, source = match.rule, store.book(match.rule.book_id), store.source(match.rule)
    conditions = []
    for cond, status, ev in zip(rule.conditions, match.statuses, match.evidence):
        cited = [facts[i] for i in ev.split(",")] if ev else []
        because = " / ".join(dict.fromkeys(f.quote or f.text for f in cited)) or None
        conditions.append(
            ConditionResult(text=cond.text, status=status, because=because)
        )
    return Citation(
        rule_id=rule.rule_id, symbol=rule.symbol, meaning=rule.meaning, conditions=conditions,
        polarity=rule.polarity, quote=_SPACED_STOP.sub(r"\1", rule.quote), quote_en=rule.quote_en,
        machine_translated=rule.machine_translated, evidence=rule.evidence,
        locator=book.locate(rule.page), edition=book.edition, url=book.link(rule.page),
        title=book.title, title_en=book.title_en, genre=book.genre, author_en=book.author_en, reliability_tier=source.tier,
        school=source.school, school_label=SCHOOLS[source.school], reported_from=source.reported_from,
        one_dreamer=source.one_dreamer,
        author_note=book.author_note, attribution_note=book.attribution_note, grave=rule.grave,
        caution=ONE_DREAMER if source.one_dreamer else AGAINST_MOOD if pleasant and rule.polarity == "bad" else None,
    )


def _unmatched(parse: DreamParse, readings: list[SymbolReading]) -> list[str]:
    covered = {r.symbol for r in readings if r.applies or r.general}
    return [s.symbol for s in parse.symbols if s.central and s.symbol not in covered]


def _strength(
    parse: DreamParse, matches: list[Match], readings: list[SymbolReading], store: RuleStore, judged: bool
) -> Strength:
    central = [s.symbol for s in parse.symbols if s.central] or [s.symbol for s in parse.symbols]
    by_symbol = {r.symbol: r for r in readings}
    specific = sum(
        1 for s in central if s in by_symbol and any(not c.one_dreamer for c in by_symbol[s].applies)
    )
    any_hit = any(not c.one_dreamer for r in readings for c in (*r.applies, *r.general))
    if central and specific == len(central):
        match = "strong"
    elif specific:
        match = "partial"
    else:
        match = "weak" if any_hit else "none"

    backing = [
        m.rule for m in matches
        if m.symbol in central and m.verdict == ("applies" if specific else "general")
        and not store.source(m.rule).one_dreamer
    ]
    open_near = [m for m in matches if m.verdict == "open" and m.met and m.symbol in central]
    if parse.degraded or not judged or not parse.facts:
        detail = "sparse"
    else:
        detail = "partial" if open_near else "complete"
    return Strength(
        match=match,
        agreement=_agreement(backing),
        independent_sources=independent_books(backing) if backing else 0,
        detail=detail,
    )


# --- overview prose ---------------------------------------------------------------------

WRITER = """You write a short overview of what Islamic sources say about one dream.

You get the dream's facts and a list of SOURCES (S1, S2, ...), each a meaning a book gives and why it fits. \
Write 2 to 4 plain English sentences for the dreamer.
- Every sentence reports one or more sources and lists their labels ("S1"). No sentence without a source.
- Say only what the sources say. Do not add psychology, advice, reassurance, or links between symbols that no \
source makes.
- Each sentence must stand alone if the others are removed: name the author or, for the Qur'an and hadith, the \
person who gave that interpretation; do not open with "He also".
- Report, never predict: "al-Nābulsī reads this as...", "is taken to mean...", not "you will...".
- Take the sources in the order given: the Qur'an and authentic hadith first, then the scholars, dream manuals last.
- A Qur'an or hadith source records how one particular dream was interpreted. Say whose, as the source does: "In an \
authentic hadith, the Prophet ﷺ interpreted milk he drank in a dream as knowledge". Never say that he or the \
Qur'an interprets THIS dream.
- A source marked "dream manual" ranks below the others. Call it a dream manual, and name its author's school \
("the Sufi author al-Nābulsī"). If a source is "reporting from" someone, say so.
- Lead with sources whose conditions the dream met. Use general meanings only for what is left.
- If sources disagree, say so plainly.
- No sentence about the sources themselves (how many there are, that they are general or conditional).
- Do not quote Arabic, name yourself, or mention "S1" in the text."""

_LABELS = re.compile(r"\s*[(\[]\s*S\d+(?:\s*(?:,|;|and|&)\s*S\d+)*\s*[)\]]")

WRITER_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["sentences"],
    "properties": {
        "sentences": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["text", "sources"],
                "properties": {
                    "text": {"type": "string"},
                    "sources": {"type": "array", "items": {"type": "string"}},
                },
            },
        }
    },
}


def _writer_schema(labels: list[str]) -> dict:
    """Sources can only be cited by label: a writer that cites them by author loses every sentence."""
    schema = copy.deepcopy(WRITER_SCHEMA)
    schema["properties"]["sentences"]["items"]["properties"]["sources"]["items"]["enum"] = labels
    return schema


CHECKER = """You check a text against its sources. For each numbered sentence decide whether EVERYTHING it \
claims is stated by the sources listed for it. It is unsupported if it adds a meaning, a cause, advice, a \
prediction about the reader, a stronger certainty, or a wrong attribution. Rewording is fine."""

CHECKER_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["verdicts"],
    "properties": {
        "verdicts": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["sentence", "supported"],
                "properties": {"sentence": {"type": "integer"}, "supported": {"type": "boolean"}},
            },
        }
    },
}


def _overview(
    parse: DreamParse, readings: list[SymbolReading], client: LLMClient | None
) -> list[OverviewSentence]:
    # General meanings of background details (the bed in "she was ill in bed") stay in the list below.
    main = [r for r in readings if r.central and (r.applies or r.general)] or readings
    cites = [c for r in readings for c in _told(r, with_general=r in main)]
    cites.sort(key=lambda c: c.reliability_tier)
    grave = [c for c in cites if c.grave]
    cites = [c for c in cites if not c.grave]
    if not cites and not grave:
        return [OverviewSentence(text=NOTHING_TO_TELL, rule_ids=[])]
    if not cites:
        return [OverviewSentence(text=GRAVE_ONLY, rule_ids=[c.rule_id for c in grave])]
    fallback = _plain_overview(readings, {c.rule_id for c in cites})
    if client is None or not client.enabled:
        return fallback
    labels = {f"S{i}": c for i, c in enumerate(cites, 1)}
    lines = {k: _source_line(c) for k, c in labels.items()}
    facts = "\n".join(f"- {f.text}" for f in parse.facts) or "- (no further detail)"
    try:
        raw = client.chat_json(
            system=WRITER, user=f"DREAM\n{facts}\n\nSOURCES\n" + "\n".join(f"{k}: {v}" for k, v in lines.items()),
            schema=_writer_schema(list(labels)), name="overview", max_tokens=1500,
        )
        drafts = [
            (_LABELS.sub("", s["text"]).strip(), [x for x in s["sources"] if x in labels])
            for s in raw.get("sentences") or []
        ]
        drafts = [d for d in drafts if d[0] and d[1]]
        if not drafts:
            return fallback
        listing = "\n\n".join(
            f"{i}. {text}\n" + "\n".join(f"   source: {lines[k]}" for k in keys)
            for i, (text, keys) in enumerate(drafts, 1)
        )
        checked = client.chat_json(
            system=CHECKER, user=listing, schema=CHECKER_SCHEMA, name="check", max_tokens=1000
        )
    except LLMError as exc:
        log.error("Overview prose unavailable, listing meanings instead: %s", exc)
        return fallback
    ok = {v["sentence"] for v in checked.get("verdicts") or [] if v["supported"]}
    kept = [
        OverviewSentence(text=text, rule_ids=[labels[k].rule_id for k in keys])
        for i, (text, keys) in enumerate(drafts, 1)
        if i in ok
    ]
    kept = list({tuple(sorted(s.rule_ids)): s for s in reversed(kept)}.values())[::-1]  # the same source told twice
    # If checking removed what was said about a symbol, restate its best rule plainly instead of losing it.
    told = {i for s in kept for i in s.rule_ids}
    for r in readings:
        ids = {c.rule_id for c in (r.applies or r.general)}
        if r.central and not ids & told:
            kept += [s for s in fallback if ids & set(s.rule_ids)]
    return kept or fallback


def _told(reading: SymbolReading, *, with_general: bool) -> list[Citation]:
    """What the overview says about one symbol. The cards below it always show every school.

    A lower-ranked source is told only when it fits more of the dream than all those above it. A general meaning is
    told when nothing specific is, or when only a dream manual is specific and a higher source speaks generally.
    """
    applies = _leading(reading.applies)
    general = [c for c in _leading(reading.general) if c.caution is None or not applies] if with_general else []
    if applies:
        general = [c for c in general if c.reliability_tier <= 2 < min(a.reliability_tier for a in applies)]
    return applies + general


def _leading(cites: list[Citation]) -> list[Citation]:
    out: list[Citation] = []
    for tier in sorted({c.reliability_tier for c in cites if not c.one_dreamer}):
        most = max((_met(c) for c in out), default=-1)
        out += [c for c in cites if c.reliability_tier == tier and not c.one_dreamer and _met(c) > most]
    return out


def _met(c: Citation) -> int:
    return sum(x.status == "met" for x in c.conditions)


def _source_line(c: Citation) -> str:
    met = "; ".join(x.text for x in c.conditions if x.status == "met")
    why = f"because: {met}" if met else "general meaning, no condition"
    verse = f", citing {c.evidence}" if c.evidence else ""
    said = f", reporting from {c.reported_from}" if c.reported_from else ""
    kind = f", {c.genre}" if c.school != "revelation" else ""
    return f"[{c.author_en}, {_WRITER_SCHOOL[c.school]}{kind}{said}{verse}] {c.symbol} -> {c.meaning} ({why})"


_WRITER_SCHOOL = {
    "revelation": "revelation", "salafi": "Salafi scholar", "sunni": "Sunni author", "sufi": "Sufi author",
    "unverified": "author not verified",
}


def _who(c: Citation) -> str:
    if c.school == "revelation":
        return c.author_en
    said = f", reporting from {c.reported_from}" if c.reported_from else ""
    return f"{c.author_en} ({_WRITER_SCHOOL[c.school]}{said})"


def _plain_overview(readings: list[SymbolReading], tellable: set[str]) -> list[OverviewSentence]:
    """Direct restatement of the best source per symbol; needs no model and no checking."""
    out = []
    for r in readings:
        best = [c for c in (*r.applies, *r.general) if c.rule_id in tellable][:1]
        for c in best:
            meaning = c.meaning.rstrip(".")
            out.append(
                OverviewSentence(text=f"On the {r.symbol}, {_who(c)}: {meaning}.", rule_ids=[c.rule_id])
            )
    return out[:4]
