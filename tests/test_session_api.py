import json
from datetime import UTC, datetime, timedelta

import pytest
from conftest import BED, BITES, KILLS, RULES, FakeLLM, dream_json, judge_by
from fastapi.testclient import TestClient

from ru_ya.api.deps import get_orchestrator
from ru_ya.api.main import app
from ru_ya.knowledge.store import RuleStore
from ru_ya.models.session import SessionCreate
from ru_ya.orchestrator.session import InMemorySessionStore, SessionOrchestrator

Q = {"dreamer_state": "neutral", "dream_time": "unknown", "repetition": "once", "waking_emotion": "fear"}


def client_for(store, llm) -> TestClient:
    orch = SessionOrchestrator(rules=store, client=llm)
    app.dependency_overrides[get_orchestrator] = lambda: orch
    return TestClient(app)


@pytest.fixture(autouse=True)
def _reset():
    yield
    app.dependency_overrides.clear()


def start(api: TestClient, narrative: str) -> dict:
    sid = api.post("/api/v1/sessions", json={"language": "en"}).json()["id"]
    assert api.put(f"/api/v1/sessions/{sid}/questionnaire", json=Q).status_code == 200
    resp = api.post(f"/api/v1/sessions/{sid}/dream", json={"narrative": narrative})
    assert resp.status_code == 200, resp.text
    return resp.json()


def finish(api: TestClient, sid: str) -> dict:
    lines = api.post(f"/api/v1/sessions/{sid}/conclude").text.splitlines()
    return json.loads([x for x in lines if x.startswith("data:")][-1][5:])


def writer(text, supported=True):
    return {
        "overview": {"sentences": [{"text": text, "sources": ["S1"]}, {"text": "You will be rich.", "sources": []}]},
        "check": {"verdicts": [{"sentence": 1, "supported": supported}]},
    }


KILLED = dream_json([("snake", "حية", "snake")], [("The dreamer kills the snake", "killed a snake")])
BITTEN = dream_json([("snake", "حية", "snake")], [("The snake bites the dreamer", "snake bit me")])


def killed_llm(**kw):
    return FakeLLM(dream=KILLED, conditions=judge_by({KILLS: ("met", "F1")}), **{**writer("It reads as victory."), **kw})


def test_opposite_dreams_get_opposite_readings(store):
    api = client_for(store, killed_llm())
    killed = finish(api, start(api, "I killed a snake")["id"])
    api = client_for(store, FakeLLM(dream=BITTEN, conditions=judge_by({BITES: ("met", "F1")})))
    bitten = finish(api, start(api, "A snake bit me")["id"])
    assert killed["readings"][0]["applies"][0]["meaning"] == "Victory over an enemy"
    assert bitten["readings"][0]["applies"][0]["meaning"] == "Harm from an enemy"
    cited = killed["readings"][0]["applies"][0]
    assert cited["quote"] == "ومن رأى أنه قتل حية فإنه يظفر بعدوه" and cited["locator"] == "p. 1"
    assert cited["conditions"][0]["because"] == "killed a snake"


def test_no_snake_abstains(store):
    api = client_for(store, FakeLLM(dream=dream_json(absent=["snake"])))
    out = finish(api, start(api, "I did not see a snake")["id"])
    assert out["abstained"] and out["readings"] == [] and out["overview"] == [] and out["message"]


def test_overview_keeps_only_sourced_and_supported_sentences(store):
    api = client_for(store, killed_llm())
    out = finish(api, start(api, "I killed a snake")["id"])
    assert [s["text"] for s in out["overview"]] == ["It reads as victory."]
    assert out["overview"][0]["rule_ids"] == ["shahin-1"]
    api = client_for(store, killed_llm(**writer("You are destined to win.", supported=False)))
    out = finish(api, start(api, "I killed a snake")["id"])
    assert all("destined" not in s["text"] for s in out["overview"])
    assert out["overview"][0]["rule_ids"] == ["shahin-1"]  # plain restatement of the rule instead


def test_follow_up_answer_changes_the_reading(store):
    def questions(user):
        n = next(line.split(".")[0] for line in user.splitlines() if BED in line)
        return {"questions": [{
            "question_en": "Where was the snake?", "question_ar": "أين كانت الحية؟", "covers": [int(n)],
            "options": [
                {"label_en": "On my bed", "label_ar": "على فراشي", "satisfies": [int(n)]},
                {"label_en": "Elsewhere", "label_ar": "في مكان آخر", "satisfies": []},
            ]}]}

    api = client_for(store, killed_llm(questions=questions))
    snap = start(api, "I killed a snake")
    assert snap["state"] == "awaiting_followups"
    slot = snap["pending_follow_ups"][0]["slot"]
    snap = api.post(f"/api/v1/sessions/{snap['id']}/follow-ups", json={"answers": {slot: "o1"}}).json()
    assert snap["state"] == "ready_to_conclude"
    out = finish(api, snap["id"])
    grave = [c for c in out["readings"][0]["applies"] if c["meaning"] == "The death of his wife"]
    assert grave and grave[0]["grave"]
    assert all("death" not in s["text"].lower() for s in out["overview"])
    assert out["strength"]["agreement"] == "differ"


def test_grave_meanings_are_kept_out_of_the_summary():
    only_grave = RuleStore([RULES[2]])
    llm = FakeLLM(dream=KILLED, conditions=judge_by({KILLS: ("met", "F1"), BED: ("met", "F1")}))
    api = client_for(only_grave, llm)
    out = finish(api, start(api, "I killed a snake")["id"])
    assert not out["abstained"] and out["readings"][0]["applies"][0]["grave"]
    assert "folded below" in out["overview"][0]["text"]


def test_model_outage_is_reported_not_hidden(store):
    api = client_for(store, FakeLLM())  # every call fails
    out = finish(api, start(api, "I killed a snake")["id"])
    assert out["degraded"] and out["abstained"]


def test_self_harm_is_refused_with_help(store):
    api = client_for(store, FakeLLM())
    snap = start(api, "I want to end my life. I saw a snake.")
    assert snap["state"] == "refused"
    out = finish(api, snap["id"])
    assert out["refused"] and "findahelpline" in out["message"]


def test_order_is_enforced_and_sessions_can_be_deleted(store):
    api = client_for(store, FakeLLM())
    sid = api.post("/api/v1/sessions", json={"language": "en"}).json()["id"]
    assert api.post(f"/api/v1/sessions/{sid}/dream", json={"narrative": "x"}).status_code == 400
    assert api.delete(f"/api/v1/sessions/{sid}").status_code == 204
    assert api.get(f"/api/v1/sessions/{sid}").status_code == 404


def test_sessions_are_purged_after_the_ttl():
    now = [datetime(2026, 1, 1, tzinfo=UTC)]
    sessions = InMemorySessionStore(ttl=timedelta(hours=24), clock=lambda: now[0])
    record = sessions.create(SessionCreate())
    now[0] += timedelta(hours=23)
    assert sessions.get(record.id) is record
    now[0] += timedelta(hours=2)
    assert sessions.purge_expired() == 1 and sessions.get(record.id) is None


def test_health_says_when_there_are_no_rules():
    api = client_for(RuleStore([]), FakeLLM())
    assert api.get("/health").json()["ready"] is False


def test_sources_are_listed_by_rank_with_what_was_read_from_each(store):
    got = client_for(store, None).get("/api/v1/sources").json()
    ranks = [s["rank"] for s in got["sources"]]
    assert ranks == sorted(ranks) and got["total"] == len(RULES)
    counts = {s["book_id"]: s["interpretations"] for s in got["sources"]}
    assert counts["shahin"] == 3 and counts["ghannam"] == 0  # known, but nothing read from it here
