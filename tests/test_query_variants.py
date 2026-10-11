from ru_ya.models.dream import DreamGraph, SettingNode
from ru_ya.retrieve.query_variants import build_query_variants


def test_snake_gets_arabic_and_english_queries():
    graph = DreamGraph(
        symbols=["snake"],
        actions=["seeing"],
        setting=SettingNode(day_night="night"),
    )
    qs = build_query_variants(graph, narrative="I saw a snake at night")
    joined = " ".join(qs)
    assert "snake" in joined
    assert "حية" in joined or "ثعبان" in joined
    assert "ليل" in joined
