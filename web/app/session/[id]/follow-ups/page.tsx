"use client";

import { FormEvent, use, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { SiteHeader } from "@/components/SiteHeader";
import { SiteFooter } from "@/components/SiteFooter";
import { FlowSteps } from "@/components/FlowSteps";
import { answerFollowUps, getSession } from "@/lib/api";
import type { FollowUpQuestion, SessionSnapshot } from "@/lib/api-types";

export default function FollowUpsPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const router = useRouter();
  const [session, setSession] = useState<SessionSnapshot | null>(null);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    getSession(id)
      .then((snap) => {
        setSession(snap);
        if (snap.state === "ready_to_conclude" || snap.state === "concluded") {
          router.replace(`/session/${id}/conclusion`);
        }
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Load failed"));
  }, [id, router]);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!session) return;
    setBusy(true);
    setError(null);
    try {
      const snap = await answerFollowUps(id, answers);
      setSession(snap);
      if (snap.state === "awaiting_followups") {
        setAnswers({});
      } else {
        router.push(`/session/${id}/conclusion`);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Submit failed");
    } finally {
      setBusy(false);
    }
  }

  const questions: FollowUpQuestion[] = session?.pending_follow_ups ?? [];

  return (
    <div className="page-shell">
      <SiteHeader />
      <main className="page-main">
        <FlowSteps current="clarify" />
        <header className="page-intro">
          <p className="eyebrow">
            Step 3 · Clarify · Round {(session?.follow_up_round ?? 0) + 1} of{" "}
            {session?.max_follow_up_rounds ?? 3}
          </p>
          <h1>A few details more</h1>
          <p className="lead">
            Answer only what is asked. These slots help the retrieval avoid guessing.
          </p>
        </header>

        <form className="intake-form" onSubmit={onSubmit}>
          {questions.map((q) => (
            <fieldset key={q.slot}>
              <legend>{q.prompt_en}</legend>
              <input
                type="text"
                value={answers[q.slot] ?? ""}
                onChange={(e) =>
                  setAnswers({ ...answers, [q.slot]: e.target.value })
                }
                required
              />
            </fieldset>
          ))}
          {!questions.length ? (
            <p className="muted">No pending questions — continue to the reading.</p>
          ) : null}
          <div className="row page-actions">
            <button type="submit" className="btn-primary" disabled={busy}>
              {busy ? "Saving…" : "Continue to reading"}
            </button>
          </div>
        </form>
        {error ? <p className="error">{error}</p> : null}
      </main>
      <SiteFooter />
    </div>
  );
}
