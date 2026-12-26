"use client";

import { FormEvent, use, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { SiteHeader } from "@/components/SiteHeader";
import { SiteFooter } from "@/components/SiteFooter";
import { FlowSteps } from "@/components/FlowSteps";
import { answerFollowUps, getSession, isGone } from "@/lib/api";
import type { SessionSnapshot } from "@/lib/api-types";

const OWN_WORDS = "own_words";

export default function FollowUpsPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const router = useRouter();
  const [session, setSession] = useState<SessionSnapshot | null>(null);
  const [picked, setPicked] = useState<Record<string, string>>({});
  const [ownWords, setOwnWords] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    getSession(id)
      .then((snap) => {
        setSession(snap);
        if (snap.state !== "awaiting_followups") {
          router.replace(`/session/${id}/conclusion`);
        }
      })
      .catch((e) => {
        if (isGone(e)) router.replace("/begin");
        else setError(e instanceof Error ? e.message : "Could not load the questions");
      });
  }, [id, router]);

  const questions = session?.pending_follow_ups ?? [];

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const answers: Record<string, string> = {};
    for (const q of questions) {
      const value = picked[q.slot] === OWN_WORDS ? ownWords[q.slot]?.trim() : picked[q.slot];
      if (value) answers[q.slot] = value;
    }
    try {
      const snap = await answerFollowUps(id, answers);
      if (snap.state === "awaiting_followups") {
        setPicked({});
        setOwnWords({});
        setSession(snap);
        setBusy(false);
        window.scrollTo({ top: 0 });
      } else {
        router.push(`/session/${id}/conclusion`);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save your answers");
      setBusy(false);
    }
  }

  return (
    <div className="page-shell">
      <SiteHeader />
      <main className="page-main">
        <FlowSteps current="clarify" />
        <header className="page-intro">
          <p className="eyebrow">Step 3 · Clarify</p>
          <h1>A few details that matter</h1>
          <p className="lead">
            The sources give different meanings depending on these details. If you don&apos;t
            remember, say so. A guess would only make the reading less accurate.
          </p>
        </header>

        {session?.understood.length ? (
          <details className="understood">
            <summary>What Ru-ya understood from your dream</summary>
            <ul>
              {session.understood.map((fact) => (
                <li key={fact}>{fact}</li>
              ))}
            </ul>
          </details>
        ) : null}

        {!session && !error ? <p className="muted" role="status">Loading the questions…</p> : null}
        <form className="intake-form" onSubmit={onSubmit} hidden={!questions.length}>
          {questions.map((q) => (
            <fieldset key={q.slot}>
              <legend>{q.prompt_en}</legend>
              <div className="choices">
                {[...q.options, { value: OWN_WORDS, label_en: "Something else" }].map((o) => (
                  <label key={o.value} className="choice">
                    <input
                      type="radio"
                      name={q.slot}
                      value={o.value}
                      checked={picked[q.slot] === o.value}
                      onChange={() => setPicked({ ...picked, [q.slot]: o.value })}
                    />
                    <span>{o.label_en}</span>
                  </label>
                ))}
              </div>
              {picked[q.slot] === OWN_WORDS ? (
                <input
                  type="text"
                  aria-label={`Your answer: ${q.prompt_en}`}
                  maxLength={500}
                  value={ownWords[q.slot] ?? ""}
                  onChange={(e) => setOwnWords({ ...ownWords, [q.slot]: e.target.value })}
                  placeholder="In your own words"
                />
              ) : null}
            </fieldset>
          ))}
          <div className="row page-actions">
            <button type="submit" className="btn-primary" disabled={busy || !session}>
              {busy ? "Saving…" : "Continue"}
            </button>
          </div>
        </form>
        {error ? <p className="error" role="alert">{error}</p> : null}
      </main>
      <SiteFooter />
    </div>
  );
}
