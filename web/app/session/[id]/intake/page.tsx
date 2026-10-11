"use client";

import { FormEvent, use, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { SiteHeader } from "@/components/SiteHeader";
import { SiteFooter } from "@/components/SiteFooter";
import { FlowSteps } from "@/components/FlowSteps";
import { DreamNarrativeField } from "@/components/DreamNarrativeField";
import { saveQuestionnaire, submitDream } from "@/lib/api";
import type { Questionnaire } from "@/lib/api-types";
import {
  DREAM_TIME,
  DREAMER_STATE,
  REPETITION,
  SENSITIVE_FLAGS,
  WAKING_EMOTION,
} from "@/lib/labels";

const DEFAULT: Questionnaire = {
  dreamer_state: "neutral",
  dream_time: "unknown",
  repetition: "once",
  waking_emotion: "confusion",
  locale_context: "",
  sensitive_flags: ["none"],
};

export default function IntakePage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const router = useRouter();
  const [form, setForm] = useState<Questionnaire>(DEFAULT);
  const [narrative, setNarrative] = useState("");
  const [phase, setPhase] = useState<"context" | "dream">("context");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onQuestionnaire(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await saveQuestionnaire(id, {
        ...form,
        locale_context: form.locale_context || null,
      });
      setPhase("dream");
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Could not save answers";
      if (/session not found/i.test(msg)) {
        router.replace("/begin");
        return;
      }
      setError(msg);
    } finally {
      setBusy(false);
    }
  }

  async function onDream(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const snap = await submitDream(id, narrative);
      if (snap.state === "awaiting_followups") {
        router.push(`/session/${id}/follow-ups`);
      } else {
        router.push(`/session/${id}/conclusion`);
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Could not submit dream";
      if (/session not found/i.test(msg)) {
        router.replace("/begin");
        return;
      }
      setError(msg);
      setBusy(false);
    }
  }

  return (
    <div className="page-shell">
      <SiteHeader />
      <main className="page-main">
        <FlowSteps current={phase === "context" ? "context" : "dream"} />

        {phase === "context" ? (
          <>
            <header className="page-intro">
              <p className="eyebrow">Step 1 · Context</p>
              <h1>Predefined questions</h1>
              <p className="lead">
                These answers shape retrieval and caution. There are no wrong choices —
                pick what fits best.
              </p>
            </header>

            <form className="intake-form" onSubmit={onQuestionnaire}>
              <fieldset>
                <legend>How were you when you slept?</legend>
                <select
                  value={form.dreamer_state}
                  onChange={(e) =>
                    setForm({ ...form, dreamer_state: e.target.value })
                  }
                  required
                >
                  {DREAMER_STATE.map((o) => (
                    <option key={o.value} value={o.value}>
                      {o.label}
                    </option>
                  ))}
                </select>
              </fieldset>

              <fieldset>
                <legend>When did the dream occur?</legend>
                <select
                  value={form.dream_time}
                  onChange={(e) => setForm({ ...form, dream_time: e.target.value })}
                  required
                >
                  {DREAM_TIME.map((o) => (
                    <option key={o.value} value={o.value}>
                      {o.label}
                    </option>
                  ))}
                </select>
              </fieldset>

              <fieldset>
                <legend>Has this happened before?</legend>
                <select
                  value={form.repetition}
                  onChange={(e) => setForm({ ...form, repetition: e.target.value })}
                  required
                >
                  {REPETITION.map((o) => (
                    <option key={o.value} value={o.value}>
                      {o.label}
                    </option>
                  ))}
                </select>
              </fieldset>

              <fieldset>
                <legend>How did you feel on waking?</legend>
                <select
                  value={form.waking_emotion}
                  onChange={(e) =>
                    setForm({ ...form, waking_emotion: e.target.value })
                  }
                  required
                >
                  {WAKING_EMOTION.map((o) => (
                    <option key={o.value} value={o.value}>
                      {o.label}
                    </option>
                  ))}
                </select>
              </fieldset>

              <fieldset>
                <legend>Life or locale context (optional)</legend>
                <input
                  type="text"
                  value={form.locale_context ?? ""}
                  onChange={(e) =>
                    setForm({ ...form, locale_context: e.target.value })
                  }
                  placeholder="e.g. exam season, travel, family matter…"
                />
              </fieldset>

              <fieldset>
                <legend>Any sensitive themes?</legend>
                <select
                  value={form.sensitive_flags[0] ?? "none"}
                  onChange={(e) =>
                    setForm({ ...form, sensitive_flags: [e.target.value] })
                  }
                  required
                >
                  {SENSITIVE_FLAGS.map((o) => (
                    <option key={o.value} value={o.value}>
                      {o.label}
                    </option>
                  ))}
                </select>
              </fieldset>

              <div className="row page-actions">
                <button type="submit" className="btn-primary" disabled={busy}>
                  {busy ? "Saving…" : "Continue to dream"}
                </button>
                <Link href="/begin" className="btn-ghost">
                  Back
                </Link>
              </div>
            </form>
          </>
        ) : (
          <>
            <header className="page-intro">
              <p className="eyebrow">Step 2 · Dream</p>
              <h1>Describe what you saw</h1>
              <p className="lead">
                Type in the box, or tap the mic to record — tap again and your words are
                written into the same field. First mic use downloads a small on-device
                speech model. English or Arabic is fine; the reading comes back in English
                with Arabic citations.
              </p>
            </header>

            <form className="intake-form" onSubmit={onDream}>
              <fieldset>
                <legend>Dream narrative</legend>
                <DreamNarrativeField
                  value={narrative}
                  onChange={setNarrative}
                  disabled={busy}
                  required
                  placeholder="I saw…"
                />
              </fieldset>
              <div className="row page-actions">
                <button
                  type="submit"
                  className="btn-primary"
                  disabled={busy || !narrative.trim()}
                >
                  {busy ? "Submitting…" : "Continue"}
                </button>
                <button
                  type="button"
                  className="btn-ghost"
                  onClick={() => setPhase("context")}
                  disabled={busy}
                >
                  Edit questions
                </button>
              </div>
            </form>
          </>
        )}

        {error ? <p className="error">{error}</p> : null}
      </main>
      <SiteFooter />
    </div>
  );
}
