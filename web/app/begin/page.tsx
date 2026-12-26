"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { SiteHeader } from "@/components/SiteHeader";
import { SiteFooter } from "@/components/SiteFooter";
import { FlowSteps } from "@/components/FlowSteps";
import { createSession } from "@/lib/api";

const PREVIEW_QUESTIONS = [
  "How were you when you slept: calm, anxious, grieving, ill?",
  "When did the dream occur: the last third of the night, after Fajr, a nap?",
  "Did it come once, or does it keep coming back?",
  "How did you feel on waking?",
  "Then a few about the dream itself, only where the answer would change the reading.",
];

export default function BeginPage() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function start() {
    setBusy(true);
    setError(null);
    try {
      // Product UI outputs English explanations; Arabic stays in citations.
      const session = await createSession("en");
      router.push(`/session/${session.id}/intake`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not start a session");
      setBusy(false);
    }
  }

  return (
    <div className="page-shell">
      <SiteHeader />
      <main className="page-main">
        <FlowSteps current="prepare" />
        <header className="page-intro">
          <p className="eyebrow">Before you begin</p>
          <h1>How Ru-ya works</h1>
          <p className="lead">
            The sources set conditions: the same snake means one thing if you killed it and another if it
            bit you. Ru-ya checks those conditions against your dream and reports the ones that fit.
          </p>
        </header>

        <section className="explain-block">
          <h2>The path</h2>
          <ol className="path-list">
            <li>
              <strong>Context</strong>: how you were, when it happened, and how you woke.
            </li>
            <li>
              <strong>Dream</strong>: your narrative in your own words.
            </li>
            <li>
              <strong>Clarify</strong>: only questions whose answer would change the reading.
            </li>
            <li>
              <strong>Reading</strong>: what the sources say, grouped by school and scholar, with the
              Arabic, the English and the reference.
            </li>
          </ol>
        </section>

        <section className="explain-block">
          <h2>Questions you will be asked</h2>
          <ul className="preview-questions">
            {PREVIEW_QUESTIONS.map((q) => (
              <li key={q}>{q}</li>
            ))}
          </ul>
        </section>

        <section className="explain-block">
          <h2>What this is not</h2>
          <p className="muted prose">
            Ru-ya does not know the unseen and does not issue fatwas. If the books say nothing
            that fits, it says so instead of inventing a meaning. Your dream is sent to a
            language-model provider to be read, and is deleted here within 24 hours.{" "}
            <Link href="/about">Read the fuller about page</Link>.
          </p>
        </section>

        <div className="row page-actions">
          <button type="button" className="btn-primary" onClick={start} disabled={busy}>
            {busy ? "Opening session…" : "Start with the questions"}
          </button>
          <Link href="/" className="btn-ghost">
            Back
          </Link>
        </div>
        {error ? <p className="error" role="alert">{error}</p> : null}
      </main>
      <SiteFooter />
    </div>
  );
}
