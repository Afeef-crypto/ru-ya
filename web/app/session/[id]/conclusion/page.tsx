"use client";

import { use, useEffect, useState } from "react";
import Link from "next/link";
import { CitationsBySchool } from "@/components/CitationCard";
import { FlowSteps } from "@/components/FlowSteps";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import { concludeSession, discardSession, getConclusion, getSession, isGone } from "@/lib/api";
import type { Citation, ConclusionPayload, SymbolReading } from "@/lib/api-types";
import { agreementLabel, DETAIL, MATCH, NATURE } from "@/lib/labels";

export default function ConclusionPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const [reading, setReading] = useState<ConclusionPayload | null>(null);
  const [understood, setUnderstood] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [gone, setGone] = useState(false);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const snap = await getSession(id);
        if (cancelled) return;
        setUnderstood(snap.understood);
        const finished = snap.state === "concluded" || snap.state === "refused";
        const result = finished ? await getConclusion(id) : await concludeSession(id);
        if (!cancelled) setReading(result);
      } catch (e) {
        if (cancelled) return;
        if (isGone(e)) setGone(true);
        else setError(e instanceof Error ? e.message : "Could not finish the reading");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [id]);

  return (
    <div className="page-shell">
      <SiteHeader />
      <main className="page-main page-main-wide">
        <FlowSteps current="reading" />
        <header className="page-intro">
          <p className="eyebrow">Step 4 · Reading</p>
          <h1>{gone ? "This reading is gone" : title(reading)}</h1>
        </header>

        {gone ? (
          <p className="lead">
            Dreams are kept for 24 hours, or until you delete them or the server restarts. Nothing of it is left.
          </p>
        ) : null}
        {!reading && !error && !gone ? (
          <div className="reading-wait" aria-live="polite">
            <p>Comparing your dream with the sources. This can take a minute.</p>
          </div>
        ) : null}

        {reading ? <Reading reading={reading} understood={understood} /> : null}
        {error ? <p className="error" role="alert">{error}</p> : null}

        <div className="row page-actions">
          <button
            type="button"
            className="btn-primary"
            hidden={gone}
            onClick={async () => {
              try {
                await discardSession(id);
              } catch {
                /* already expired or deleted */
              }
              window.location.href = "/";
            }}
          >
            Delete this dream
          </button>
          <Link href="/begin" className="btn-ghost">
            New reading
          </Link>
        </div>
      </main>
      <SiteFooter />
    </div>
  );
}

function title(r: ConclusionPayload | null): string {
  if (!r) return "Your reading";
  if (r.refused) return "Ru-ya can\u2019t read this";
  return r.abstained ? "The sources are silent on this one" : "What the sources say";
}

function Reading({ reading: r, understood }: { reading: ConclusionPayload; understood: string[] }) {
  if (r.refused) return <p className="lead">{r.message}</p>;
  const narrations = new Map(r.narrations.map((n) => [n.narration_id, n]));
  return (
    <>
      {r.degraded ? (
        <p className="notice" role="status">
          The language model was unavailable, so your dream was only checked for keywords. Please
          try again later for a proper reading.
        </p>
      ) : null}
      {r.notices.map((n) => (
        <p key={n} className="notice" role="status">
          {n}
        </p>
      ))}

      {r.abstained ? (
        <p className="lead">{r.message}</p>
      ) : (
        <>
          <section className="explain-block overview">
            {r.overview.map((s) => (
              <p key={s.text}>
                {s.text} <SourceLinks ids={s.rule_ids} readings={r.readings} />
              </p>
            ))}
            <p className="muted">
              These are possibilities the sources record, not a prediction and not a fatwa.
            </p>
          </section>

          <section className="explain-block" aria-labelledby="strength" hidden={r.degraded}>
            <h2 id="strength">How well supported this is</h2>
            <dl className="ratings">
              <dt>Match</dt>
              <dd>{MATCH[r.strength.match]}</dd>
              <dt>Sources</dt>
              <dd>{agreementLabel(r.strength)}</dd>
              <dt>Detail</dt>
              <dd>{DETAIL[r.strength.detail]}</dd>
            </dl>
          </section>
        </>
      )}

      {r.readings.map((s) => (
        <SymbolSection key={s.symbol} reading={s} />
      ))}

      {!r.abstained && r.unmatched.length ? (
        <section className="explain-block">
          <h2>Not covered</h2>
          <p className="muted">
            No source Ru-ya holds has anything that fits: {r.unmatched.join(", ")}.
          </p>
        </section>
      ) : null}

      <section className="explain-block">
        <h2>What kind of dream was it?</h2>
        <p>{NATURE[r.nature.label]}.</p>
        {r.nature.indicators.map((i) => (
          <p key={i.because} className="muted">
            {i.because} ({narrations.get(i.narration_id)?.reference})
          </p>
        ))}
        {r.adab ? (
          <div className="adab-note">
            <h3>What the Sunnah advises</h3>
            <p>{r.adab.text}</p>
          </div>
        ) : null}
        {r.narrations.length ? (
          <details>
            <summary>Read the hadith</summary>
            {r.narrations.map((n) => (
              <article key={n.narration_id} className="citation-card">
                <h4 className="citation-title">
                  {n.reference} · {n.grade}
                </h4>
                <blockquote className="arabic-excerpt" lang="ar" dir="rtl">
                  {n.text_ar}
                </blockquote>
                <p className="muted">{n.text_en}</p>
              </article>
            ))}
          </details>
        ) : null}
      </section>

      {understood.length ? (
        <details className="understood">
          <summary>What Ru-ya understood from your dream</summary>
          <ul>
            {understood.map((fact) => (
              <li key={fact}>{fact}</li>
            ))}
          </ul>
          <p className="muted">If something here is wrong, the reading is too. Start a new one.</p>
        </details>
      ) : null}
    </>
  );
}

function SourceLinks({ ids, readings }: { ids: string[]; readings: SymbolReading[] }) {
  const all = new Map(
    readings.flatMap((r) => [...r.applies, ...r.general]).map((c): [string, Citation] => [c.rule_id, c]),
  );
  return (
    <span className="source-links">
      {ids.map((id) => {
        const c = all.get(id);
        return c ? (
          <a key={id} href={`#${id}`}>
            {c.school === "revelation" ? c.locator : `${c.author_en}, ${c.locator}`}
          </a>
        ) : null;
      })}
    </span>
  );
}

function SymbolSection({ reading: s }: { reading: SymbolReading }) {
  const grave = [...s.applies, ...s.general, ...s.open].filter((c) => c.grave);
  const applies = s.applies.filter((c) => !c.grave);
  const general = s.general.filter((c) => !c.grave);
  const open = s.open.filter((c) => !c.grave);
  // The same caution applies to every unwelcome general meaning, so it is said once.
  const shared = general.find((c) => c.caution && !c.one_dreamer)?.caution;
  return (
    <section className="explain-block">
      <h2 className="symbol-heading">{s.symbol}</h2>
      <p className="muted">
        You said “{s.user_quote}”. {agreementLabel(s)}.
      </p>
      <CitationsBySchool citations={applies} />
      {general.length ? (
        <details open={!applies.length}>
          <summary>General meanings</summary>
          {shared ? <p className="notice">{shared}</p> : null}
          <CitationsBySchool citations={general.map((c) => (c.one_dreamer ? c : { ...c, caution: null }))} />
        </details>
      ) : null}
      {open.length ? (
        <details>
          <summary>Would apply only if a missing detail were true</summary>
          <CitationsBySchool citations={open} />
        </details>
      ) : null}
      {grave.length ? (
        <details>
          <summary>
            {grave.length === 1 ? "One meaning speaks" : `${grave.length} meanings speak`} of death or
            illness. Open only if you want to read {grave.length === 1 ? "it" : "them"}
          </summary>
          <p className="muted">
            The authors recorded these as possibilities, often contradicting each other. They are not a
            prediction about you or anyone you know.
          </p>
          <CitationsBySchool citations={grave} />
        </details>
      ) : null}
    </section>
  );
}
