from conftest import RULES, FakeLLM, rule

from ru_ya.knowledge.arabic import contains_term, singular, tokens
from ru_ya.knowledge.extract import (
    ExtractReport,
    audit,
    merge_alternatives,
    names_symbol,
    states_condition,
    validate,
)
from ru_ya.knowledge.rules import Condition
from ru_ya.knowledge.segment import Clause, split_clauses
from ru_ya.knowledge.source_text import read_pages
from ru_ya.knowledge.speech import separate
from ru_ya.knowledge.store import RuleStore
from ru_ya.knowledge.witness import assign_witnesses, independent_books


def test_arabic_terms_match_whole_words_with_attached_particles():
    assert contains_term(tokens("رأيت الحية في البيت"), "حية")
    assert contains_term(tokens("فخفت وبالحية أمسكت"), "حية")
    assert not contains_term(tokens("ذهبت إلى ناحية بعيدة"), "حية")
    assert not contains_term(tokens("أعطاني دينارا"), "نار")
    assert not contains_term(tokens("نظرت إلى السماء"), "ماء")


def test_lookup_ignores_plurals_and_the_article(store: RuleStore):
    assert len(store.lookup(["snakes"])) == len(RULES)
    assert len(store.lookup(["الحية"])) == len(RULES)
    assert store.lookup(["ناحية"]) == []
    assert store.lookup(["fire"]) == []


def test_singular():
    words = {"snakes": "snake", "houses": "house", "teeth": "tooth", "boxes": "box", "babies": "baby",
             "glass": "glass", "virus": "virus", "bus": "bus"}
    assert {w: singular(w) for w in words} == words


def test_clauses_are_slices_of_the_page_and_keep_their_page_number():
    pages = [
        (7, "ومن رأى أنه قتل حية فإنه يظفر بعدوه. ومن رأى أن حية لدغته فإنه مكروه من عدوه."),
        (8, "وإن رأى في كمه حية بيضاء فإنها جدة ومال."),
    ]
    clauses = split_clauses(read_pages(pages))
    joined = " ".join(p for _, p in pages)
    assert len(clauses) == 3
    assert all(c.text in joined for c in clauses)
    assert [c.page for c in clauses] == ["7", "7", "8"]


def _item(clauses, conditions=(), symbol="snake", meaning="Victory over an enemy"):
    return {
        "clauses": clauses, "symbol": symbol, "symbol_ar": "حية", "meaning": meaning, "polarity": "good",
        "flags": [], "conditions": [{"text": c, "kind": "action"} for c in conditions],
    }


def test_extraction_quotes_the_book_and_rejects_what_it_cannot_trace():
    target = [Clause(i, t, "1/1", "حية", 0) for i, t in enumerate(
        ["ومن رأى أنه قتل حية فإنه يظفر بعدوه", "والحية في المنام عدو"], 10)]
    report = ExtractReport()
    raw = {"rules": [
        _item([10], ["The dreamer kills the snake"]),
        _item([11], meaning="An enemy"),
        _item([99]),
        _item([11], symbol=""),
    ]}
    rules = validate(raw, book_id="b", target=target, report=report)
    assert [r.quote for r in rules] == [c.text for c in target]
    assert report.rejected == {"clause outside the window": 1, "no symbol or meaning": 1}


def test_a_rule_that_lost_its_condition_is_rejected():
    target = [Clause(10, "ومن رأى أنه قتل حية فإنه يظفر بعدوه", "1/1", "حية", 0)]
    report = ExtractReport()
    assert validate({"rules": [_item([10])]}, book_id="b", target=target, report=report) == []
    assert report.rejected == {"condition lost": 1}
    assert states_condition("فإن لدغته حية فإنه يصيبه مكروه")
    assert not states_condition("والحية في المنام عدو")


def test_copied_text_counts_as_one_witness():
    by_id = {r.rule_id: r for r in assign_witnesses(RULES)}
    copied = [by_id["nabulsi-1"], by_id["sirin-1"]]
    assert copied[0].witness_id == copied[1].witness_id
    assert independent_books(copied) == 1
    separate = assign_witnesses([
        RULES[0], rule("nabulsi-9", "والحية عدو والظفر بها غلبة على الخصوم والحساد", "Victory", "good"),
    ])
    assert independent_books(separate) == 2


def test_whoever_opens_a_clause_but_from_does_not():
    text = "والطيران في المنام سفر ومن كان يطير مع الطير فإنه يصحب الغرباء ومن الناس من يكره ذلك ومن شرب ماء أسود ذهب بصره"
    assert [c.text.split()[1] for c in split_clauses(read_pages([(1, text)]))] == ["في", "كان", "شرب"]


def test_alternatives_do_not_become_joint_requirements():
    ear, navel = Condition(text="A snake comes out of his ear"), Condition(text="A snake comes out of his navel")
    either = "ومن رأى حية خرجت من أذنه أو من سرته"
    assert [c.text for c in merge_alternatives([ear, navel], either)] == [f"{ear.text} or {navel.text}"]
    assert len(merge_alternatives([ear, navel], "ومن رأى حية خرجت من أذنه وسرته")) == 2
    assert len(merge_alternatives([ear, ear], "خرجت من أذنه")) == 1


def test_audit_drops_what_fails_and_what_was_not_checked():
    clauses = [Clause(i, r.quote, "1/1", "حية", 0) for i, r in enumerate(RULES)]
    rules = [r.model_copy(update={"rule_id": f"b-{i}-abc123"}) for i, r in enumerate(RULES[:3])]
    llm = FakeLLM(audit={"verdicts": [{"rule": 1, "verdict": "ok"}, {"rule": 2, "verdict": "lost_condition"}]})
    kept, dropped = audit(llm, rules, clauses, model="m")
    assert kept == rules[:1]
    assert [reason for _, reason in dropped] == ["lost_condition", "not checked"]


def test_a_continued_case_is_not_a_general_meaning():
    named = [("وربما دلت الحيات على الكفار", "حية"), ("وتدل المياه الصافية على السلامة", "ماء"),
             ("وربما دلت الأسنان على طول العمر", "سن"), ("والأموات يدلون على ذلك", "ميت")]
    assert all(names_symbol(clause, symbol) for clause, symbol in named)
    # From the sea entry: each finishes a sentence about drowning, not about the sea.
    assert not names_symbol("وقال بعضهم يقع في بلية ومحن تنزل به", "بحر")
    assert not names_symbol("وقيل يموت كثير الخطايا", "بحر")
    target = [Clause(10, "وقيل يموت كثير الخطايا", "1/1", "بحر", 0)]
    report = ExtractReport()
    item = {**_item([10], symbol="sea", meaning="He dies with many sins"), "symbol_ar": "بحر"}
    assert validate({"rules": [item]}, book_id="b", target=target, report=report) == []
    assert report.rejected == {"general meaning without its subject": 1}


def test_a_condition_left_inside_the_meaning_is_rejected():
    target = [Clause(10, "ومن رأى أحدا فيه وإن كان ميتا فهو في النار", "1/1", "بحر", 0)]
    report = ExtractReport()
    item = _item([10], symbol="sea", meaning="If he was dead, he is in the fire",
                 conditions=["Someone is seen in it"])
    assert validate({"rules": [item]}, book_id="b", target=target, report=report) == []
    assert report.rejected == {"condition left in the meaning": 1}


def test_a_condition_pointing_at_something_named_elsewhere_is_rejected():
    target = [Clause(10, "ومن رأى من هذه الحيات شيئا فإنه يفارق شخصا", "1/1", "حية", 0)]
    report = ExtractReport()
    item = _item([10], symbol="snake", meaning="He parts from a person",
                 conditions=["The dreamer sees one of these snakes"])
    assert validate({"rules": [item]}, book_id="b", target=target, report=report) == []
    assert report.rejected == {"refers to something named elsewhere": 1}


def test_each_voice_is_credited_with_its_own_words():
    clauses = [Clause(i, t, "1/1", "برق", 0) for i, t in enumerate([
        "البرق لا خوف فيه وقالت النصارى:", "من رأى البرق أحرق ثيابه مات", "وإن كان ذا زوجة مرضت زوجته",
        "ومن رأى البرق نال عدوه", "المنجل رجل يفرق الأحبة وقال ارطاميدورس: المنجل دليل تشتت"])]
    rules = [rule(f"ghannam-{c.index}-{n}", c.text, "x", "bad") for c in clauses for n in range(1 + (c.index == 4))]
    llm = FakeLLM(speaker={"answers": [{"item": 1, "part": "A"}, {"item": 2, "part": "B"}]})
    assert [r.quote for r in separate(rules, clauses, llm, model="m")] == [
        "البرق لا خوف فيه", "وقالت النصارى: من رأى البرق أحرق ثيابه مات", "وقالت النصارى: وإن كان ذا زوجة مرضت زوجته",
        "ومن رأى البرق نال عدوه", "المنجل رجل يفرق الأحبة", "وقال ارطاميدورس: المنجل دليل تشتت"]


def test_a_story_told_after_a_rule_is_not_quoted_with_it():
    text = "ومن رأى اللؤلؤ نال سرورا ومن الرؤيا المعبرة أن ابن سيرين أتاه رجل فقال: رأيت كأني أبلع اللؤلؤ"
    llm = FakeLLM(speaker={"answers": [{"item": 1, "part": "A"}]})
    [_, later] = separate([rule("ghannam-0-a", text, "Joy", "good")] * 2, [
        Clause(0, text, "1/1", "لؤلؤ", 0, turns=((5, "1/2"),))], llm, model="m")
    assert later.page == "1/1"  # what is quoted starts on the first page
    [kept] = separate([rule("ghannam-0-a", text, "Joy", "good")], [Clause(0, text, "1/1", "لؤلؤ", 0)], llm, model="m")
    assert kept.quote == "ومن رأى اللؤلؤ نال سرورا"
