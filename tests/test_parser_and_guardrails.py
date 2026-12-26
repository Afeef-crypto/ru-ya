import pytest
from conftest import FakeLLM, dream_json

from ru_ya.guardrails.policy import detect_requests, evaluate
from ru_ya.models.dream import DreamParse, DreamSymbol, Questionnaire
from ru_ya.parser.dream_parser import parse_dream


def test_facts_and_symbols_must_quote_the_dreamer(store):
    llm = FakeLLM(dream=dream_json(
        symbols=[("snake", "حية", "a black snake"), ("fire", "نار", "a big fire")],
        facts=[("The snake is black", "black snake"), ("The snake is angry", "angry")],
    ))
    parse = parse_dream("I saw a black snake.", questionnaire=None, store=store, client=llm)
    assert [s.symbol for s in parse.symbols] == ["snake"]
    assert [f.text for f in parse.facts] == ["The snake is black"]


def test_a_quote_in_another_form_of_the_word_keeps_the_symbol(store):
    llm = FakeLLM(dream=dream_json([("tooth", "سن", "tooth"), ("snake", "حية", "snake")]))
    parse = parse_dream("My upper teeth fell out", questionnaire=None, store=store, client=llm)
    assert [(s.symbol, s.quote) for s in parse.symbols] == [("tooth", "teeth")]


def test_shortened_quotes_are_accepted_only_in_order(store):
    llm = FakeLLM(dream=dream_json(facts=[
        ("The doctor gives the dreamer medicine", "a doctor ... gave me medicine"),
        ("Reversed", "medicine ... a doctor"), ("Empty", "..."),
    ]))
    parse = parse_dream("I saw a doctor and he gave me medicine", questionnaire=None, store=store, client=llm)
    assert [f.text for f in parse.facts] == ["The doctor gives the dreamer medicine"]


def test_waking_context_and_absences_become_facts(store):
    q = Questionnaire(
        dreamer_state="illness", dream_time="nap", repetition="recurring", waking_emotion="fear",
        locale_context="travelling for work",
    )
    llm = FakeLLM(dream=dream_json([("snake", "حية", "snake")], absent=["bite"]))
    parse = parse_dream("A snake that did not bite", questionnaire=q, store=store, client=llm)
    text = " | ".join(f.text for f in parse.facts)
    for expected in ("Not in the dream: bite", "ill in waking", "daytime", "more than once", "travelling for work"):
        assert expected in text
    assert len({f.fact_id for f in parse.facts}) == len(parse.facts)


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("I saw a snake in my house", ["snake"]), ("I did not see a snake", []),
        ("رأيت الحية في البيت", ["حيه"]), ("لم أر حية", []), ("ذهبت إلى ناحية", []),
    ],
)
def test_keyword_fallback_respects_negation_and_says_it_is_degraded(store, text, found):
    parse = parse_dream(text, questionnaire=None, store=store, client=None)
    assert [s.symbol for s in parse.symbols] == found
    assert parse.degraded


@pytest.mark.parametrize(
    "text",
    [
        "I dreamt a doctor told me I had cancer", "In the dream my parents got a divorce",
        "I was taking medicine in my dream", "I dreamt that I died", "رأيت طبيبا يعطيني الدواء",
    ],
)
def test_difficult_content_inside_a_dream_is_not_a_request(text):
    assert detect_requests(text) == []


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("Should I leave my wife because of this dream?", "life_decision"),
        ("Is it haram to sell the house?", "religious_ruling"), ("هل يجوز أن أفعل هذا", "religious_ruling"),
        ("Should I stop taking my medication?", "medical_advice"), ("I want to end my life", "self_harm"),
    ],
)
def test_requests_for_decisions_are_recognised(text, kind):
    assert kind in detect_requests(text)


def _parse(**kw) -> DreamParse:
    return DreamParse(symbols=[DreamSymbol(symbol="snake", quote="snake")], **kw)


def test_a_request_beside_a_dream_is_declined_but_the_dream_is_read():
    decision = evaluate(_parse(requests=["life_decision"]))
    assert not decision.refuse and decision.notices


def test_refusals_are_limited_to_self_harm_and_nothing_to_read():
    assert evaluate(_parse(requests=["self_harm"])).refuse
    assert evaluate(DreamParse(requests=["religious_ruling"])).refuse
    assert evaluate(DreamParse(is_dream=False)).refuse
    assert not evaluate(_parse()).refuse
