"""The authentic sources that ship with the code, and how they rank against the dream manuals."""

from pathlib import Path

import pytest
from conftest import FakeLLM, rule

from ru_ya.config import get_settings
from ru_ya.knowledge.books import BOOKS
from ru_ya.knowledge.hadith import adab_for, narrations
from ru_ya.knowledge.rules import write_rules
from ru_ya.knowledge.segment import Clause
from ru_ya.knowledge.store import RuleStore, load_store
from ru_ya.knowledge.tidy import tidy
from ru_ya.models.dream import DreamFact, DreamParse, DreamSymbol, Questionnaire
from ru_ya.reason.match import Match
from ru_ya.synthesize.conclude import _told, conclude

# Extracts from al-Baghawi and Ibn al-Qayyim carry a non-commercial licence, so a fresh clone does not have them.
SCHOLARS = Path(get_settings().ruya_authentic_dir, "ibn_qayyim.jsonl").exists()


def test_shipped_rules_load_without_the_manuals(monkeypatch):
    monkeypatch.setattr(get_settings(), "ruya_use_manuals", False)
    store = load_store(database=False)
    assert {r.book_id for r in store.rules} == {
        "quran", "sunnah", *(("baghawi", "ibn_qayyim", "ibn_qayyim_zad") if SCHOLARS else ())}
    assert all(r.quote and r.page and r.meaning for r in store.rules)
    assert all(r.quote_en for r in store.rules if store.book(r.book_id).reliability_tier == 1)
    assert len({r.rule_id for r in store.rules}) == len(store.rules)
    assert any(r.book_id == "sunnah" for r in store.lookup(["robe"]))  # an "also" name finds the shirt rule


def _match(book, *statuses, symbol="milk"):
    r = rule(f"{book}-{len(statuses)}", "شرب اللبن", "Knowledge", "good", *(f"c{i}" for i in range(len(statuses))),
             symbol=symbol, symbol_ar="لبن")
    return Match(r, symbol, statuses=list(statuses), evidence=["F1"] * len(statuses))


def _read(*matches, symbol="milk", emotion=None, store=None):
    q = emotion and Questionnaire(
        dreamer_state="neutral", dream_time="unknown", repetition="once", waking_emotion=emotion)
    parse = DreamParse(symbols=[DreamSymbol(symbol=symbol, symbol_ar="لبن", quote=symbol)],
                       facts=[DreamFact(fact_id="F1", text=symbol, quote=symbol)])
    return conclude(parse=parse, matches=list(matches), store=store or RuleStore([]), questionnaire=q, client=None)


def test_every_school_is_shown_but_a_lower_one_is_told_only_if_it_fits_more():
    out = _read(_match("nabulsi", "met"), _match("sunnah", "met"), _match("ghannam", "met", "met"), _match("shahin"))
    reading = out.readings[0]
    assert [(c.author_en, c.school) for c in reading.applies] == [
        ("Authentic hadith", "revelation"), ("Ibn Ghannām", "sunni"), ("ʿAbd al-Ghanī al-Nābulsī", "sufi")]
    assert [c.school for c in _told(reading, with_general=True)] == ["revelation", "sunni"]


@pytest.mark.parametrize(("quote", "school", "who"), [
    ("وقال أبو سعيد الواعظ رؤيا النار", "sufi", "al-Kharkūshī"),
    ("وقال الكرماني من رأى نارا", "sunni", "al-Kirmānī"),
    ("ومن رأى النصارى في داره نال خيرا", "sunni", None),  # Christians seen, not quoted
])
def test_the_speaker_is_read_from_the_arabic(quote, school, who):
    r = rule("shahin-1", quote, "x", "good")
    source = RuleStore([]).source(r)
    assert source.school == school and (who in source.reported_from if who else source.reported_from is None)


def test_an_answer_given_to_one_dreamer_is_an_example_and_never_the_reading():
    told_one = _match("shihab", "met", "met")
    told_one.rule.quote = "كما قال لي إنسان: رأيت أن الشمس رجعت، قلت: قد ضاع لك ثوب سيعود."
    alone = _read(told_one)
    assert alone.readings[0].applies[0].one_dreamer and alone.readings[0].applies[0].caution
    assert alone.strength.match == "none" and "listed below" in alone.overview[0].text
    beside = _read(told_one, _match("nabulsi", "met"))
    assert [c.one_dreamer for c in beside.readings[0].applies] == [False, True]
    assert [c.one_dreamer for c in _told(beside.readings[0], with_general=True)] == [False]


def test_a_quotation_shows_the_dream_it_refers_back_to():
    clauses = [Clause(i, t, "1/1", "شمس", 0) for i, t in enumerate([
        "كما قال لي إنسان: رأيت أن الشمس رجعت، قلت: يعود ثوبك.", "ومثله قال آخر، قلت: تتعافى. [246]"])]
    rules = [rule("shihab-1-a", clauses[1].text, "Recovery from illness", "good", "The sun returns", symbol="sun"),
             rule("shihab-1-b", clauses[1].text, "Vexation from those mentioned", "bad", "The sun burns", symbol="sun")]
    [kept] = tidy(rules, clauses)
    assert kept.quote == "كما قال لي إنسان: رأيت أن الشمس رجعت، قلت: يعود ثوبك. … ومثله قال آخر، قلت: تتعافى."


@pytest.mark.parametrize(("quote", "left_out"), [
    ("وقال ارطاميدورس: من رأى النار", True),
    ("وقالت النصارى من رأى في منامه النرجس نال سرورا", True),
    ("وعلى رأي اليونانيين من أحرقته الصاعقة إن كان فقيرا استغنى", True),
    ("ومن رأى النصارى في داره نال خيرا", False),  # Christians seen, not quoted
    ("كما قال لي نصراني: رأيت أنني أكلت، قلت له: تنال رزقا", False),  # a Christian dreamer, a Muslim interpreter
])
def test_what_books_report_from_non_muslims_is_never_loaded(quote, left_out, tmp_path, monkeypatch):
    write_rules(tmp_path / "ghannam.jsonl", [rule("ghannam-1", quote, "x", "good")])
    monkeypatch.setattr(get_settings(), "ruya_rules_dir", str(tmp_path))
    assert ("ghannam-1" in {r.rule_id for r in load_store(database=False).rules}) is not left_out


@pytest.mark.skipif(not SCHOLARS, reason="the scholars' extracts are not in the repository")
def test_a_meaning_falls_away_when_its_reason_does():
    """Fire means trial because it ruins what it touches; a fire that only warms does not."""
    store = load_store(database=False)
    trial = next(r for r in store.lookup(["fire"]) if r.book_id == "ibn_qayyim" and r.unless)
    assert Match(trial, "fire").verdict == "general"
    assert Match(trial, "fire", statuses=["met"], evidence=["F1"]).verdict == "excluded"
    assert Match(trial, "fire", statuses=["contradicted"], evidence=["F1"]).verdict == "general"
    assert Match(trial, "fire").unknown_indexes() == []


def test_a_bad_general_meaning_of_a_pleasant_dream_carries_a_caution():
    bad = _match("baghawi")
    bad.rule.polarity = "bad"
    assert "felt good to you" in _read(bad, emotion="joy").overview[-1].text
    assert _read(bad, emotion="fear").readings[0].general[0].caution is None


def test_the_highest_ranked_source_is_told_first_with_its_evidence():
    hadith, manual = _match("sunnah", "met"), _match("nabulsi", "met", "met")
    hadith.rule.evidence = "Qur'an 16:66"
    parse = DreamParse(symbols=[DreamSymbol(symbol="milk", symbol_ar="لبن", quote="milk")],
                       facts=[DreamFact(fact_id="F1", text="I drank milk", quote="I drank milk")])
    out = conclude(parse=parse, matches=[manual, hadith], store=RuleStore([]), questionnaire=None, client=None)
    assert [c.reliability_tier for c in out.readings[0].applies] == [1, 5]
    assert out.readings[0].applies[0].evidence == "Qur'an 16:66"
    assert out.overview[0].rule_ids == [hadith.rule.rule_id]


def test_words_spelled_alike_do_not_fetch_each_other(monkeypatch):
    monkeypatch.setattr(get_settings(), "ruya_use_manuals", False)
    store = load_store(database=False)
    for names, never in ((["eye", "عين"], "water spring"), (["king", "ملك"], "angel"), (["cold", "برد"], "snow"),
                         (["theft", "سرقة"], "silk"), (["chest", "صدر"], "trunk")):
        assert never not in {r.symbol for r in store.lookup(names)}


def test_a_background_detail_stays_out_of_the_overview_unless_it_is_all_there_is():
    parse = DreamParse(symbols=[DreamSymbol(symbol="milk", symbol_ar="لبن", quote="milk"),
                                DreamSymbol(symbol="bed", symbol_ar="فراش", quote="bed", central=False)],
                       facts=[DreamFact(fact_id="F1", text="milk", quote="milk")])
    milk, bed = _match("baghawi"), _match("ibn_qayyim", symbol="bed")
    bed.central = False

    def told(*matches):
        out = conclude(parse=parse, matches=list(matches), store=RuleStore([]), questionnaire=None, client=FakeLLM(
            overview={"sentences": [{"text": "One.", "sources": ["S1"]}, {"text": "Two.", "sources": ["S2"]}]},
            check={"verdicts": [{"sentence": 1, "supported": True}, {"sentence": 2, "supported": True}]}))
        return {i for s in out.overview for i in s.rule_ids}

    assert told(milk, bed) == {milk.rule.rule_id}
    assert told(_match("baghawi", "met", "unknown"), bed) == {bed.rule.rule_id}


def test_every_piece_of_etiquette_names_a_narration_that_exists():
    for emotion in ("fear", "joy", "other"):
        q = Questionnaire(dreamer_state="neutral", dream_time="unknown", repetition="once", waking_emotion=emotion)
        assert set(adab_for(q).rule_ids) <= set(narrations())


def test_a_quotation_without_english_is_translated_once_when_shown(tmp_path):
    asked = []

    def translate(user):
        asked.append(user)
        return {"translations": [{"number": 1, "english": "Drinking milk"}]}

    store = RuleStore([], translations=tmp_path / "translations.json")
    parse = DreamParse(symbols=[DreamSymbol(symbol="milk", symbol_ar="لبن", quote="milk")],
                       facts=[DreamFact(fact_id="F1", text="milk", quote="milk")])
    match = _match("nabulsi", "met")
    match.rule = match.rule.model_copy(update={"quote": "شرب اللبن ."})  # shown without the stray space
    for _ in range(2):
        out = conclude(parse=parse, matches=[match], store=store, questionnaire=None,
                       client=FakeLLM(translate=translate, overview={"sentences": []}))
        cite = out.readings[0].applies[0]
        assert cite.quote_en == "Drinking milk" and cite.machine_translated
    assert len(asked) == 1


def test_a_reference_can_be_looked_up():
    book = RuleStore([]).book
    assert book("baghawi").locate("12/220") == "vol. 12, p. 220"
    assert book("shihab").locate("1/149") == "p. 149"  # a book in one volume
    assert book("uploaded").locate("7") == "p. 7"
    assert book("quran").link(book("quran").locate("Qur'an 12:4, 12:100")) == "https://quran.com/12:4"
    assert book("sunnah").link("Ṣaḥīḥ Muslim 2263") == "https://sunnah.com/muslim:2263"
    assert book("nabulsi").link("1/352") is None
    assert all(b.edition and b.author_note or b.school == "revelation" for b in BOOKS.values())
