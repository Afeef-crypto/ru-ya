import pytest
from conftest import BED, BITES, KILLS, WHITE, FakeLLM, judge_by, rule

from ru_ya.knowledge.store import RuleStore
from ru_ya.llm.client import LLMError
from ru_ya.models.dream import UNSURE, DreamFact, DreamParse, DreamSymbol, FollowUpQuestion, QuestionOption
from ru_ya.reason.match import find_candidates, judge
from ru_ya.reason.questions import Probe, QuestionPlan, apply_answer, build_plan, gain


def snake(*facts: str, absent=()) -> DreamParse:
    return DreamParse(
        symbols=[DreamSymbol(symbol="snake", symbol_ar="حية", quote="snake")],
        facts=[DreamFact(fact_id=f"F{i}", text=t, quote=t) for i, t in enumerate(facts, 1)],
        absent=list(absent),
    )


def run(store, parse, table):
    matches = find_candidates(parse, store)
    assert judge(matches, parse, FakeLLM(conditions=judge_by(table)))
    return {m.rule.rule_id: m for m in matches}


def test_killed_and_bitten_reach_opposite_rules(store):
    killed = run(store, snake("I killed the snake"), {KILLS: ("met", "F1")})
    bitten = run(store, snake("The snake bit me"), {BITES: ("met", "F1")})
    assert [k for k, m in killed.items() if m.verdict == "applies"] == ["shahin-1"]
    assert [k for k, m in bitten.items() if m.verdict == "applies"] == ["shahin-2"]


def test_an_absent_symbol_finds_nothing_but_an_absent_event_does_not_hide_the_symbol(store):
    assert find_candidates(snake(absent=["snakes"]), store) == []
    assert find_candidates(snake(absent=["snake bite"]), store)


def test_contradicted_rules_are_excluded_and_partial_ones_stay_open(store):
    m = run(store, snake("I killed it", "It was in the street"), {KILLS: ("met", "F1"), BED: ("contradicted", "F2")})
    assert m["nabulsi-1"].verdict == "excluded"
    m = run(store, snake("I killed it"), {KILLS: ("met", "F1")})
    assert m["nabulsi-1"].verdict == "open"


def test_two_facts_may_settle_a_condition_together(store):
    m = run(store, snake("I hit it", "It died"), {KILLS: ("met", "F1, F2")})
    assert m["shahin-1"].verdict == "applies" and m["shahin-1"].evidence == ["F1,F2"]


@pytest.mark.parametrize("fact", ["", "F9", "F1, F9"])
def test_a_judgement_without_a_real_fact_is_not_believed(store, fact):
    m = run(store, snake("I saw a snake"), {KILLS: ("met", fact)})
    assert m["shahin-1"].verdict == "open"


def test_a_second_reader_can_withdraw_a_match(store):
    parse = snake("I killed the snake")
    matches = find_candidates(parse, store)
    llm = FakeLLM(conditions=judge_by({KILLS: ("met", "F1"), WHITE: ("met", "F1")}),
                  confirm=judge_by({KILLS: ("met", "F1")}))
    assert judge(matches, parse, llm)
    assert [m.rule.rule_id for m in matches if m.verdict == "applies"] == ["shahin-1"]


def test_a_claim_is_withdrawn_when_the_second_reader_cannot_be_reached(store):
    parse = snake("I killed the snake")
    matches = find_candidates(parse, store)

    def down(_):
        raise LLMError("no credit")

    assert not judge(matches, parse, FakeLLM(conditions=judge_by({KILLS: ("met", "F1")}), confirm=down))
    assert not [m for m in matches if m.verdict == "applies"]


def test_no_model_means_unjudged_not_guessed(store):
    parse = snake("I killed the snake")
    matches = find_candidates(parse, store)
    assert not judge(matches, parse, None)
    assert {m.verdict for m in matches} == {"open"}


def _probe(satisfies) -> Probe:
    options = [QuestionOption(value=v, label_en=v) for v in (*satisfies, UNSURE)]
    return Probe(FollowUpQuestion(slot="q1", prompt_en="Where was it?", options=options), {BED}, satisfies)


def test_questions_are_ranked_by_what_they_can_change(store):
    matches = list(run(store, snake("I killed it"), {KILLS: ("met", "F1")}).values())
    useful = _probe({"bed": {BED}, "elsewhere": set()})
    assert gain(useful, matches) == pytest.approx(1.0)
    assert gain(_probe({"red": set(), "blue": set()}), matches) == 0.0
    plan = QuestionPlan([useful])
    assert [q.slot for q in plan.next_round(matches)] == ["q1"]
    assert plan.next_round(matches) == []  # never asked twice


@pytest.mark.parametrize(
    ("answer", "verdict"), [("bed", "applies"), ("elsewhere", "excluded"), (UNSURE, "open")]
)
def test_answers_settle_conditions_and_unsure_settles_nothing(store, answer, verdict):
    parse = snake("I killed it")
    matches = find_candidates(parse, store)
    judge(matches, parse, FakeLLM(conditions=judge_by({KILLS: ("met", "F1")})))
    probe = _probe({"bed": {BED}, "elsewhere": set()})
    assert apply_answer(probe, answer, matches, parse)
    assert next(m for m in matches if m.rule.rule_id == "nabulsi-1").verdict == verdict


def test_every_generated_question_offers_i_dont_remember(store):
    parse = snake("I saw a snake")
    matches = find_candidates(parse, store)
    listed = [KILLS, BITES, BED, WHITE]

    def questions(user):
        numbers = {t: i for i, line in enumerate(user.split("DETAILS\n")[1].splitlines(), 1) for t in listed if t in line}
        return {"questions": [{
            "question_en": "What happened?", "question_ar": "ماذا حدث؟", "covers": [numbers[KILLS], numbers[BITES], 999],
            "options": [
                {"label_en": "I killed it", "label_ar": "قتلتها", "satisfies": [numbers[KILLS]]},
                {"label_en": "It bit me", "label_ar": "لدغتني", "satisfies": [numbers[BITES]]},
            ]}]}

    plan = build_plan(matches, parse, FakeLLM(questions=questions))
    asked = plan.next_round(matches)
    assert asked[0].options[-1].value == UNSURE
    apply_answer(plan.find("q1"), "o1", matches, parse)
    verdicts = {m.rule.rule_id: m.verdict for m in matches}
    assert verdicts["shahin-1"] == "applies" and verdicts["shahin-2"] == "excluded"


def test_dying_and_the_dead_share_an_entry_but_not_general_meanings():
    store = RuleStore([
        rule("b-1", "q", "Honour", "good", "The dreamer dies", symbol="death", symbol_ar="موت"),
        rule("b-2", "q", "Marriage", "good", symbol="death", symbol_ar="موت"),
        rule("b-3", "q", "Provision", "good", "The dead person gives food", symbol="deceased person", symbol_ar="ميت"),
    ])
    parse = DreamParse(symbols=[DreamSymbol(symbol="dead person", symbol_ar="ميت", quote="x")])
    assert {m.rule.rule_id for m in find_candidates(parse, store)} == {"b-1", "b-3"}


def test_waking_facts_are_labelled_apart_from_the_dream(store):
    parse = snake("I saw a snake")
    parse.facts.append(DreamFact(fact_id="F2", text="The dreamer is ill", origin="questionnaire"))
    llm = FakeLLM(conditions={"results": []})
    judge(find_candidates(parse, store), parse, llm)
    prompt = llm.calls[0][1]
    assert prompt.index("IN THE DREAM") < prompt.index("F1") < prompt.index("WAKING LIFE") < prompt.index("F2")


def test_a_long_entry_does_not_leave_the_other_symbols_unread(monkeypatch):
    monkeypatch.setattr("ru_ya.reason.match.TOTAL", 10)
    rules = [rule(f"b-{i}", "x", "m", "good", f"The snake does {i}") for i in range(50)]
    rules += [rule(f"c-{i}", "x", "m", "good", f"The tooth does {i}", symbol="tooth", symbol_ar="سن") for i in range(3)]
    parse = snake()
    parse.symbols.append(DreamSymbol(symbol="tooth", symbol_ar="سن", quote="tooth", central=False))
    found = [m.symbol for m in find_candidates(parse, RuleStore(rules))]
    assert len(found) == 10 and found.count("tooth") == 3


def test_no_question_about_what_the_dreamer_would_have_told_or_about_another_age():
    store = RuleStore([
        rule("b-1", "q", "Honour", "good", "The dreamer eats the snake"),
        rule("b-2", "q", "Joy", "good", "The snake is white"),
        rule("b-3", "q", "Freedom", "good", "The dreamer is a slave"),
    ])
    parse = snake("I saw a snake")
    matches = find_candidates(parse, store)
    listed = []

    def questions(user):
        listed.extend(user.split("DETAILS\n")[1].splitlines())
        return {"questions": [{
            "question_en": f"{text}?", "question_ar": "؟", "covers": [i], "asks_about": kind,
            "options": [{"label_en": "Yes", "label_ar": "نعم", "satisfies": [i]},
                        {"label_en": "No", "label_ar": "لا", "satisfies": []}],
        } for i, (text, kind) in enumerate(((x, "striking event" if "eats" in x else "ordinary detail") for x in listed), 1)]}

    asked = build_plan(matches, parse, FakeLLM(questions=questions)).next_round(matches)
    assert len(listed) == 2 and not any("slave" in x for x in listed)
    assert [("white" in q.prompt_en) for q in asked] == [True]
