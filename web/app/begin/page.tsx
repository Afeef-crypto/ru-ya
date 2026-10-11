"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { SiteHeader } from "@/components/SiteHeader";
import { SiteFooter } from "@/components/SiteFooter";
import { FlowSteps } from "@/components/FlowSteps";
import { createSession } from "@/lib/api";

const PREVIEW_QUESTIONS = [
  "How were you when you slept — calm, anxious, grieving, ill…?",
  "When did the dream occur — last third of the night, after Fajr, a nap…?",
  "Was it once, recurring, or a similar theme?",
  "How did you feel on waking?",
  "Any sensitive themes (sacred figures, death, distress…)?",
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
            You answer a short set of predefined questions, describe the dream, then
            Ru-ya retrieves curated classical material and drafts a cautious English
            reading. Arabic passages appear as citations — the sources behind the
            wording.
          </p>
        </header>

        <section className="explain-block">
          <h2>The path</h2>
          <ol className="path-list">
            <li>
              <strong>Context</strong> — predefined questions about state, timing,
              repetition, and sensitivity.
            </li>
            <li>
              <strong>Dream</strong> — your narrative in your own words.
            </li>
            <li>
              <strong>Clarify</strong> — only if a few details are still missing.
            </li>
            <li>
              <strong>Reading</strong> — English explanation and conclusion, with
              Arabic source excerpts linked as citations.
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
            Ru-ya does not claim unseen knowledge, issue fatwas, or keep your dream by
            default (sessions expire). If evidence is weak, it abstains rather than
            inventing meaning.{" "}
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
        {error ? <p className="error">{error}</p> : null}
      </main>
      <SiteFooter />
    </div>
  );
}
