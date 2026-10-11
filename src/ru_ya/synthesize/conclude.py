"""Draft cite-or-abstain conclusions grounded in source excerpts."""

from __future__ import annotations

import json
import re
from typing import Any

from ru_ya.models.conclusion import (
    Claim,
    ClassificationResult,
    ConclusionPayload,
    Disagreement,
    EvidenceItem,
)
from ru_ya.models.dream import DreamGraph
from ru_ya.models.retrieval import EvidenceMatrix, MergedHit, RetrievalResult
from ru_ya.retrieve.excerpt_quality import (
    clean_excerpt,
    english_surface_gloss,
    is_mostly_arabic,
    is_usable_excerpt,
    snip_at_boundary,
)
from ru_ya.verify.confidence import score_confidence

_SYMBOL_MIRRORS: dict[str, tuple[str, ...]] = {
    "house": ("بيت", "منزل", "دار", "house", "home", "palace"),
    "store": ("سوق", "دكان", "متجر", "store", "shop", "market"),
    "friends": ("صديق", "أصدقاء", "زميل", "friend", "friends"),
    "darkness": ("ظلام", "ظلمة", "dark", "darkness"),
    "lost": ("ضائع", "تائه", "حيران", "lost", "confused"),
    "snake": ("حية", "ثعبان", "snake"),
    "water": ("ماء", "نهر", "بحر", "water", "river", "sea"),
    "marriage": ("زواج", "نكاح", "زوجة", "زوج", "marriage", "wedding", "spouse"),
    "family": ("أهل", "أسرة", "family"),
    "child": ("ولد", "طفل", "ابن", "بنت", "child", "son", "daughter"),
    "classmate": ("صديق", "زميل", "classmate", "friend"),
}


def synthesize_conclusion(
    *,
    graph: DreamGraph,
    retrieval: RetrievalResult,
    matrix: EvidenceMatrix,
    accumulated_facts: dict[str, Any] | None = None,
    confidence_ceiling: int = 100,
    language: str = "en",
    narrative: str | None = None,
) -> ConclusionPayload:
    facts = accumulated_facts or {}
    language = "en" if language != "ar" else "ar"
    narrative = narrative or facts.get("narrative")

    confidence = score_confidence(
        graph=graph,
        retrieval=retrieval,
        matrix=matrix,
        accumulated_facts=facts,
        confidence_ceiling=confidence_ceiling,
    )

    quality_hits = _filter_quality_hits(retrieval.hits)
    symbol_relevant = _hits_touching_symbols(graph, quality_hits)
    display_hits = _rank_evidence_hits(graph, quality_hits, symbol_relevant)
    evidence_items = [_to_evidence(h, graph) for h in display_hits]
    evidence_items = _translate_evidence(evidence_items)
    classification = _classify(graph, retrieval)
    adab_hit = _pick_adab_hit(quality_hits)

    # Thin symbol match → lower effective confidence for the UI
    if not symbol_relevant and confidence.score > 55:
        confidence.score = min(confidence.score, 55)

    if confidence.breakdown.evidence_coverage < 0.08 or not quality_hits:
        return ConclusionPayload(
            classification=classification,
            conclusion_md=_abstain_text(language),
            claims=[],
            disagreements=[],
            confidence=confidence,
            gaps=list(facts.get("unknown_slots") or graph.missing_slots),
            evidence=evidence_items,
            abstained=True,
            adab=_adab_block(adab_hit, language),
        )

    claims: list[Claim] = []
    disagreements: list[Disagreement] = []
    seen_snips: set[str] = set()
    for cluster in matrix.clusters:
        cluster_hits = [
            h
            for h in quality_hits
            if h.chunk_id in cluster.hit_ids and is_usable_excerpt(h.text_original)
        ]
        cites = list(
            dict.fromkeys(_cite_label(h) for h in cluster_hits if _cite_label(h))
        )
        if not cites:
            continue
        text = _claim_from_hits(
            claim_key=cluster.claim_key,
            relation=cluster.relation,
            notes=cluster.notes,
            hits=cluster_hits,
            language=language,
            evidence_items=evidence_items,
        )
        snip_key = _claim_snip_key(cluster_hits)
        if snip_key and snip_key in seen_snips and not cluster.claim_key.startswith(
            "symbol:"
        ):
            continue
        if snip_key:
            seen_snips.add(snip_key)
        claims.append(Claim(text=text, citation_ids=cites))
        if cluster.relation in ("disagree", "qualify") or cluster.downranked:
            disagreements.append(
                Disagreement(
                    claim_key=cluster.claim_key,
                    summary=cluster.notes
                    or "Sources qualify or condition this interpretation.",
                    citation_ids=cites,
                )
            )

    conclusion_md = _draft_markdown(
        language=language,
        classification=classification,
        claims=claims,
        disagreements=disagreements,
        confidence_score=confidence.score,
        graph=graph,
        narrative=narrative,
        hits=display_hits,
        symbol_relevant=symbol_relevant,
        evidence_items=evidence_items,
    )
    conclusion_md = _maybe_llm_interpret(
        draft_md=conclusion_md,
        claims=claims,
        evidence_items=evidence_items,
        classification=classification,
        graph=graph,
        facts=facts,
        narrative=narrative,
        symbol_relevant=bool(symbol_relevant),
    )

    return ConclusionPayload(
        classification=classification,
        conclusion_md=conclusion_md,
        claims=claims,
        disagreements=disagreements,
        confidence=confidence,
        gaps=list(facts.get("unknown_slots") or graph.missing_slots),
        evidence=evidence_items,
        abstained=False,
        adab=_adab_block(adab_hit, language),
    )


def _filter_quality_hits(hits: list[MergedHit]) -> list[MergedHit]:
    return [h for h in hits if is_usable_excerpt(h.text_original)]


def _rank_evidence_hits(
    graph: DreamGraph,
    quality_hits: list[MergedHit],
    symbol_relevant: list[MergedHit],
) -> list[MergedHit]:
    preferred_ids = {h.chunk_id for h in symbol_relevant}
    ranked = sorted(
        quality_hits,
        key=lambda h: (
            1 if h.chunk_id in preferred_ids else 0,
            float(h.score or 0.0),
            float(h.semantic or 0.0),
            len(clean_excerpt(h.text_original)),
        ),
        reverse=True,
    )
    if preferred_ids:
        primary = [h for h in ranked if h.chunk_id in preferred_ids][:6]
        secondary = [h for h in ranked if h.chunk_id not in preferred_ids][:2]
        return primary + secondary
    return ranked[:6]


def _cite_label(hit: MergedHit) -> str:
    title = (hit.metadata or {}).get("document_title")
    if title:
        short = str(title)
        if len(short) > 72:
            short = short[:69] + "…"
        page = (hit.metadata or {}).get("page")
        return f"{short}" + (f" p.{page}" if page is not None else "")
    return hit.cite_key or hit.citation_id or hit.chunk_id


def _matched_symbols(graph: DreamGraph, hit: MergedHit) -> list[str]:
    blob = clean_excerpt(hit.text_original).lower()
    matched: list[str] = []
    for sym in graph.symbols or []:
        key = sym.lower()
        if key in blob:
            matched.append(sym)
            continue
        mirrors = _SYMBOL_MIRRORS.get(key, ())
        if any(m.lower() in blob for m in mirrors):
            matched.append(sym)
    return matched


def _relevance_note(graph: DreamGraph, hit: MergedHit) -> str:
    matched = _matched_symbols(graph, hit)
    if matched:
        return f"Relevant context I found for: {', '.join(matched[:4])}."
    tags = hit.metadata.get("topic_tags") or []
    if any(t in ("adab", "taxonomy", "classification") for t in tags):
        return "Relevant context I found on dream etiquette / classification."
    blob = hit.text_original.lower()
    if any(k in blob for k in ("seek refuge", "يستعذ", "تعوذ", "فليبصق")):
        return "Relevant context I found on dream etiquette (adab)."
    return "Secondary context — only use if it clearly fits your scene."


def _to_evidence(hit: MergedHit, graph: DreamGraph) -> EvidenceItem:
    meta = hit.metadata or {}
    cleaned = clean_excerpt(hit.text_original)
    display = snip_at_boundary(cleaned, limit=900)
    gloss = english_surface_gloss(cleaned)
    return EvidenceItem(
        citation_id=hit.citation_id,
        cite_key=hit.cite_key,
        excerpt=display,
        gloss_en=gloss,
        relevance_note=_relevance_note(graph, hit),
        reliability_tier=hit.reliability_tier,
        hadith_grade=hit.hadith_grade,
        author=hit.author,
        title=meta.get("document_title") or meta.get("title"),
        source_scope=hit.source_scope,
        pending_scholar_review=hit.pending_scholar_review,
        volume=meta.get("volume"),
        page=str(meta["page"]) if meta.get("page") is not None else None,
    )


def _translate_evidence(items: list[EvidenceItem]) -> list[EvidenceItem]:
    """Ensure Arabic excerpts get a real English translation via LLM when needed."""
    need: list[tuple[int, str]] = []
    for i, ev in enumerate(items):
        if not is_mostly_arabic(ev.excerpt):
            if not ev.gloss_en:
                ev.gloss_en = english_surface_gloss(ev.excerpt) or snip_at_boundary(
                    ev.excerpt, limit=280
                )
            continue
        # Already have a real translation (not the placeholder)
        if ev.gloss_en and not ev.gloss_en.startswith("Classical Arabic passage"):
            continue
        need.append((i, ev.excerpt))

    if not need:
        return items

    try:
        from ru_ya.llm.client import get_llm_client

        client = get_llm_client()
        if not client.enabled:
            for i, _ in need:
                items[i].gloss_en = (
                    "English translation unavailable (LLM not configured). "
                    "Arabic quotation is shown below."
                )
            return items
    except Exception:  # noqa: BLE001
        return items

    payload = [{"i": i, "ar": text[:700]} for i, text in need[:8]]
    prompt = (
        "Translate each Arabic dream-interpretation excerpt into clear English. "
        "Return ONLY JSON: {\"translations\":[{\"i\":0,\"en\":\"...\"},...]}. "
        "Translate faithfully; do not invent dream meanings.\n\n"
        f"{json.dumps(payload, ensure_ascii=False)}"
    )
    try:
        raw = client.chat(
            [
                {
                    "role": "system",
                    "content": "You translate classical Arabic tabir excerpts into English.",
                },
                {"role": "user", "content": prompt},
            ],
            max_tokens=1600,
            temperature=0.1,
        )
        data = _parse_json_object(raw)
        for row in data.get("translations") or []:
            idx = int(row["i"])
            en = str(row.get("en") or "").strip()
            if 0 <= idx < len(items) and en:
                items[idx].gloss_en = en
    except Exception:  # noqa: BLE001
        for i, _ in need:
            if not items[i].gloss_en:
                items[i].gloss_en = (
                    "Could not translate this passage automatically. "
                    "Arabic quotation is shown below."
                )
    return items


def _parse_json_object(raw: str) -> dict[str, Any]:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.S)
        if m:
            return json.loads(m.group(0))
        raise


def _pick_adab_hit(hits: list[MergedHit]) -> MergedHit | None:
    for h in hits:
        tags = h.metadata.get("topic_tags") or []
        blob = h.text_original.lower()
        if (
            "adab" in tags
            or "فليبصق" in h.text_original
            or "seek refuge" in blob
            or "يستعذ" in h.text_original
            or "تعوذ" in h.text_original
        ):
            return h
    return None


def _hits_touching_symbols(graph: DreamGraph, hits: list[MergedHit]) -> list[MergedHit]:
    if not graph.symbols:
        return []
    return [h for h in hits if _matched_symbols(graph, h)]


def _classify(graph: DreamGraph, retrieval: RetrievalResult) -> ClassificationResult:
    emotion = (graph.dreamer_context or {}).get("waking_emotion")
    if emotion in ("fear", "distress"):
        return ClassificationResult(ruya=0.15, hulm=0.55, hadith_al_nafs=0.30, label="hulm")
    if (graph.dreamer_context or {}).get("dream_time") == "last_third_night":
        return ClassificationResult(ruya=0.45, hulm=0.20, hadith_al_nafs=0.35, label="uncertain")
    return ClassificationResult(ruya=0.25, hulm=0.25, hadith_al_nafs=0.50, label="hadith_al_nafs")


def _adab_block(hit: MergedHit | None, language: str) -> dict[str, Any]:
    if hit is None:
        return {"text": "", "citation_ids": []}
    if language == "ar":
        text = (
            "إن كانت الرؤيا مما يُسرّ فليحمد الله، وإن كانت مما يكره "
            "فليتعوذ بالله وليبصق عن يساره ثلاثاً ولا يحدّث بها على وجه يضر — حسب ما ورد في النصوص."
        )
    else:
        text = (
            "For a pleasing dream, give thanks to Allah. For a disliked dream, "
            "seek refuge with Allah, spit lightly to the left three times, and do not narrate it "
            "in a harmful way — per the relevant narrations I found."
        )
    return {
        "text": text,
        "citation_ids": [_cite_label(hit)],
    }


def _claim_snip_key(hits: list[MergedHit]) -> str:
    if not hits:
        return ""
    return snip_at_boundary(clean_excerpt(hits[0].text_original), limit=160).lower()


def _english_snip_for_hit(
    hit: MergedHit, evidence_items: list[EvidenceItem]
) -> str:
    for ev in evidence_items:
        if ev.citation_id and ev.citation_id == hit.citation_id and ev.gloss_en:
            if not ev.gloss_en.startswith("Classical Arabic") and not ev.gloss_en.startswith(
                "Could not translate"
            ) and not ev.gloss_en.startswith("English translation unavailable"):
                return snip_at_boundary(ev.gloss_en, limit=360)
        label = _cite_label(hit)
        if ev.title and ev.title in label and ev.gloss_en:
            if is_mostly_arabic(ev.excerpt):
                return snip_at_boundary(ev.gloss_en, limit=360)
    cleaned = clean_excerpt(hit.text_original)
    if is_mostly_arabic(cleaned):
        return ""
    return snip_at_boundary(cleaned, limit=360)


def _claim_from_hits(
    *,
    claim_key: str,
    relation: str,
    notes: str | None,
    hits: list[MergedHit],
    language: str,
    evidence_items: list[EvidenceItem],
) -> str:
    best = hits[0] if hits else None
    snip = _english_snip_for_hit(best, evidence_items) if best else ""
    if not snip and best:
        snip = snip_at_boundary(clean_excerpt(best.text_original), limit=360)
    src = _cite_label(best) if best else "the source I found"

    if claim_key.startswith("symbol:"):
        symbol = claim_key.split(":", 1)[1]
        base = (
            f"Regarding «{symbol}» in your dream, relevant context I found ({src}) "
            f"suggests a conditional reading"
        )
        if snip:
            base += f': "{snip}"'
        if relation != "agree":
            base += " — with qualification among sources"
        if notes:
            base += f" ({notes})"
        return base + "."

    return (
        f"On dream etiquette / classification, relevant context I found ({src}) "
        f'states: "{snip}".'
    )


def _dream_summary(graph: DreamGraph, narrative: str | None) -> str:
    parts: list[str] = []
    if narrative:
        parts.append(f'You described: "{snip_at_boundary(narrative, limit=420)}"')
    scene_bits: list[str] = []
    if graph.people:
        scene_bits.append(
            "people: " + ", ".join(p.label for p in graph.people if p.label)
        )
    if graph.setting.place_detail:
        scene_bits.append(f"place: {graph.setting.place_detail}")
    if graph.actions:
        scene_bits.append("actions: " + ", ".join(graph.actions))
    if graph.symbols:
        scene_bits.append("symbols: " + ", ".join(graph.symbols))
    if scene_bits:
        parts.append("Parsed scene — " + "; ".join(scene_bits) + ".")
    ctx = graph.dreamer_context or {}
    bits = []
    if ctx.get("dream_time"):
        bits.append(f"time={ctx['dream_time']}")
    if ctx.get("waking_emotion"):
        bits.append(f"waking emotion={ctx['waking_emotion']}")
    if ctx.get("dreamer_state"):
        bits.append(f"state={ctx['dreamer_state']}")
    if bits:
        parts.append("Context: " + "; ".join(bits) + ".")
    return " ".join(parts) if parts else "Your dream narrative was received."


def _draft_markdown(
    *,
    language: str,
    classification: ClassificationResult,
    claims: list[Claim],
    disagreements: list[Disagreement],
    confidence_score: int,
    graph: DreamGraph,
    narrative: str | None,
    hits: list[MergedHit],
    symbol_relevant: list[MergedHit],
    evidence_items: list[EvidenceItem],
) -> str:
    del language  # English product default

    lines = [
        "## Interpretation (scholarly possibility — not certainty)",
        "",
        "### Your dream (as understood)",
        _dream_summary(graph, narrative),
        "",
        f"**Suggested classification:** `{classification.label}` "
        f"(confidence {confidence_score}/100). This is a cautious label, not a ruling.",
        "",
        "### What this may mean",
    ]

    if symbol_relevant:
        lines.append(
            "Here is a cautious reading tied to elements of **your** account and the "
            "sources below — not a definitive ruling:"
        )
        # Scene-first bullets from graph
        if graph.people:
            lines.append(
                "- **People:** "
                + ", ".join(p.label for p in graph.people)
                + " — classical writers often treat companions in a dream as reflecting "
                "waking associations, influence, or concerns about those relationships; "
                "sectarian identity in a dream is usually read as a waking-life cue, not "
                "as a sectarian fatwa from the dream itself."
            )
        if graph.setting.place_detail or "store" in graph.symbols:
            lines.append(
                "- **Stopping at a store / shop:** may signal a pause, provision, or an "
                "ordinary worldly stop amid a larger journey — only if a source below "
                "speaks to markets/shops; otherwise keep this as a scene detail, not a ruling."
            )
        if "lost" in graph.symbols or "darkness" in graph.symbols or "confusion" in (
            graph.emotions or []
        ):
            lines.append(
                "- **Feeling in the dark / confused:** often aligned with uncertainty or "
                "incomplete knowledge in waking life (حديث النفس), especially with distress on waking."
            )
        if "being_led" in graph.actions or "traveling" in graph.actions:
            lines.append(
                "- **Being led to an unfamiliar place:** can indicate following others' "
                "direction — weigh whether that guidance felt trustworthy in the dream and in life."
            )
        lines.append("")
        lines.append("### Source support (why)")
        for c in claims[:5]:
            lines.append(f"- {c.text}")
    else:
        lines.append(
            "I could **not** find clear classical passages that name the same concrete "
            "symbols as your dream (friends, store, being led, confusion). "
            "So Ru-ya will **not** invent a specific symbolic meaning."
        )
        lines.append("")
        lines.append(
            "What I *can* say from general dream etiquette / classification in the sources:"
        )
        for c in claims[:3]:
            lines.append(f"- {c.text}")
        if not claims and hits:
            for h in hits[:2]:
                gloss = ""
                for ev in evidence_items:
                    if ev.citation_id == h.citation_id and ev.gloss_en:
                        gloss = ev.gloss_en
                        break
                bit = gloss or snip_at_boundary(clean_excerpt(h.text_original), limit=240)
                lines.append(f"- From {_cite_label(h)}: \"{bit}\"")

    if disagreements:
        lines.extend(["", "### Disagreement / qualification"])
        for d in disagreements:
            lines.append(f"- {d.claim_key}: {d.summary}")

    if _active_sensitivity(graph):
        lines.extend(
            [
                "",
                "### Caution",
                "Sensitivity flags require careful wording; this is not a fatwa, "
                "medical advice, or a judgment on people or sects.",
            ]
        )

    lines.extend(
        [
            "",
            "### Bottom line",
            (
                "Treat the reading above as a **possibility** grounded in the relevant "
                "context I found. Where sources are silent on your exact scene, Ru-ya stops."
                if symbol_relevant
                else "Because symbol-matched evidence is thin, the honest conclusion is "
                "uncertainty — plus adab for a distressing dream — not a forced interpretation."
            ),
        ]
    )
    return "\n".join(lines)


def _active_sensitivity(graph: DreamGraph) -> list[str]:
    return [f for f in (graph.sensitivity_flags or []) if f and f != "none"]


def _maybe_llm_interpret(
    *,
    draft_md: str,
    claims: list[Claim],
    evidence_items: list[EvidenceItem],
    classification: ClassificationResult,
    graph: DreamGraph,
    facts: dict[str, Any],
    narrative: str | None,
    symbol_relevant: bool,
) -> str:
    try:
        from ru_ya.llm.client import get_llm_client

        client = get_llm_client()
        if not client.enabled:
            return draft_md
    except Exception:  # noqa: BLE001
        return draft_md

    evidence_brief = "\n".join(
        f"- [{e.title or e.cite_key}] note={e.relevance_note}\n"
        f"  EN: {(e.gloss_en or '')[:400]}\n"
        f"  AR/source: {e.excerpt[:280]}"
        for e in evidence_items[:8]
    )
    system = (
        "You are Ru-ya. Write a clear English INTERPRETATION of THIS user's dream.\n"
        "Structure with markdown:\n"
        "## Interpretation (scholarly possibility — not certainty)\n"
        "### Your dream (as understood)\n"
        "### What this may mean\n"
        "### Source support (why)\n"
        "### Bottom line\n"
        "Rules:\n"
        "- Speak to the user's actual scenes (people, places, feelings) in plain English.\n"
        "- Every meaning claim must point to a named book/source from the evidence.\n"
        "- If evidence is only adab/taxonomy, say you cannot give a specific symbol meaning.\n"
        "- Do NOT invent symbols not in the dream. Do NOT issue fatwas about sects.\n"
        "- Never say 'retrieved'. Prefer 'relevant context I found'.\n"
        "- Keep Arabic out of the main explanation; English only (sources section is separate).\n"
        f"- symbol_relevant={symbol_relevant}. Classification={classification.label}."
    )
    user = (
        f"Dream narrative:\n{narrative or '(not provided)'}\n\n"
        f"Parsed graph: {graph.model_dump()}\n"
        f"Facts: {facts}\n"
        f"Claims:\n" + "\n".join(f"- {c.text}" for c in claims) + "\n\n"
        f"Evidence (use EN translations):\n{evidence_brief}\n\n"
        f"Draft to improve:\n{draft_md}\n"
    )
    try:
        polished = client.chat(
            [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            max_tokens=1400,
            temperature=0.25,
        ).strip()
        return polished or draft_md
    except Exception:  # noqa: BLE001
        return draft_md


def _abstain_text(language: str) -> str:
    if language == "ar":
        return (
            "لم أجد من المصادر ما يكفي لصياغة تفسير معزو. "
            "لا نختلق معنى خارج الأدلة. يمكنك إضافة تفاصيل أو رفع مصدر خاص بالجلسة."
        )
    return (
        "## Interpretation (scholarly possibility — not certainty)\n\n"
        "I could not find enough relevant context to draft a cited interpretation of your dream. "
        "Ru-ya will not invent meanings. You may add details or try again with clearer symbols."
    )
