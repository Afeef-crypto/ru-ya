"""Hadith on the kinds of dreams and on dream etiquette, and what they say about this one."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from ru_ya.models.conclusion import Narration, Nature, NatureIndicator, OverviewSentence
from ru_ya.models.dream import DreamParse, Questionnaire

_FILE = Path(__file__).resolve().parents[3] / "data" / "hadith" / "dreams.json"


@lru_cache
def narrations() -> dict[str, Narration]:
    data = json.loads(_FILE.read_text(encoding="utf-8"))
    return {n["narration_id"]: Narration(**n) for n in data["narrations"]}


def assess_nature(q: Questionnaire | None, parse: DreamParse) -> Nature:
    """List what points each way. Name a type only when every indicator agrees."""
    found: list[NatureIndicator] = []
    if q and q.waking_emotion in ("fear", "distress"):
        found.append(NatureIndicator(
            points_to="disliked_dream",
            because=f"You woke in {q.waking_emotion}. The hadith attributes the disliked, distressing dream to Shayṭān.",
            narration_id="three-types",
        ))
    if q and q.waking_emotion == "joy":
        found.append(NatureIndicator(
            points_to="glad_tidings",
            because="You woke with joy. The hadith attributes the dream one likes to Allah.",
            narration_id="liked-and-disliked",
        ))
    if parse.mirrors_waking_life:
        found.append(NatureIndicator(
            points_to="own_thoughts",
            because="You said it repeats something from your waking life. The hadith's third type comes from one's own mind.",
            narration_id="three-types",
        ))
    if q and q.dreamer_state == "anxiety":
        found.append(NatureIndicator(
            points_to="own_thoughts",
            because="You were anxious when you slept, so waking worries may be part of this dream.",
            narration_id="three-types",
        ))
    kinds = {i.points_to for i in found}
    return Nature(label=kinds.pop() if len(kinds) == 1 else "uncertain", indicators=found)


def adab_for(q: Questionnaire | None) -> OverviewSentence:
    emotion = q.waking_emotion if q else "other"
    disliked = (
        "seek refuge with Allah from its evil, spit lightly to your left three times, turn over, "
        "pray if you get up, and do not tell people about it; it will not harm you"
    )
    if emotion in ("fear", "distress"):
        text, ids = f"For a dream you dislike: {disliked}.", ["seek-refuge", "turn-over", "three-types", "liked-and-disliked"]
    elif emotion == "joy":
        text, ids = (
            "For a dream you like: thank Allah for it, and tell it only to someone you love, or to a person of "
            "knowledge or a sincere adviser."
        ), ["liked-and-disliked", "tell-whom-you-love", "whom-to-tell"]
    else:
        text = (
            "If you liked this dream, thank Allah for it and tell it only to someone you love. "
            f"If you disliked it, {disliked}."
        )
        ids = ["liked-and-disliked", "tell-whom-you-love", "seek-refuge", "turn-over", "three-types"]
    return OverviewSentence(text=text, rule_ids=ids)
