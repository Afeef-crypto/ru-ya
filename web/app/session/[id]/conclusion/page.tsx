"use client";

import { use, useEffect, useState } from "react";
import Link from "next/link";
import { SiteHeader } from "@/components/SiteHeader";
import { SiteFooter } from "@/components/SiteFooter";
import { FlowSteps } from "@/components/FlowSteps";
import { MarkdownBody } from "@/components/MarkdownBody";
import {
  concludeSession,
  discardSession,
  getConclusion,
  getSession,
} from "@/lib/api";
import type { ConclusionPayload, SessionSnapshot } from "@/lib/api-types";
import { classificationLabel } from "@/lib/labels";

const STAGE_COPY: Record<string, string> = {
  Loading: "Opening session…",
  retrieving: "Searching the curated corpus…",
  verifying: "Cross-checking sources…",
  drafting: "Drafting the English reading…",
  done: "Ready",
  concluded: "Ready",
  refused: "Withheld",
};

export default function ConclusionPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const [session, setSession] = useState<SessionSnapshot | null>(null);
  const [conclusion, setConclusion] = useState<ConclusionPayload | null>(null);
  const [status, setStatus] = useState<string>("Loading");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const snap = await getSession(id);
        if (cancelled) return;
        setSession(snap);
        if (snap.state === "concluded" || snap.state === "refused") {
          try {
            const c = await getConclusion(id);
            if (!cancelled) setConclusion(c);
          } catch {
            /* refused may still surface via conclude */
          }
          setStatus(snap.state);
          return;
        }
        setStatus("retrieving");
        const c = await concludeSession(id, (event) => {
          if (!cancelled) setStatus(event);
        });
        if (!cancelled) {
          setConclusion(c);
          setStatus(c?.abstained ? "refused" : "done");
          setSession(await getSession(id));
        }
      } catch (e) {
        if (!cancelled) {
          setError(e instanceof Error ? e.message : "Failed to draft reading");
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [id]);

  const statusLabel = STAGE_COPY[status] ?? status;

  return (
    <div className="page-shell">
      <SiteHeader />
      <main className="page-main page-main-wide">
        <FlowSteps current="reading" />
        <header className="page-intro">
          <p className="eyebrow">Step 4 · Reading</p>
          <h1>English explanation &amp; Arabic citations</h1>
          <p className="lead">
            Status: <span className="badge">{statusLabel}</span>
            {session ? <span className="badge">{session.state}</span> : null}
          </p>
        </header>

        {!conclusion && !error ? (
          <div className="reading-wait" aria-live="polite">
            <p>{statusLabel}</p>
            <p className="muted">
              Retrieval and drafting can take a moment on a large corpus.
            </p>
          </div>
        ) : null}

        {conclusion ? (
          <>
            <section className="reading-summary">
              <p className="summary-line">
                <span className="summary-k">Suggested class</span>
                <span className="summary-v">
                  {classificationLabel(conclusion.classification.label)}
                </span>
              </p>
              <p className="summary-line">
                <span className="summary-k">Confidence</span>
                <span className="summary-v">
                  {conclusion.confidence.score}/100
                  {conclusion.abstained ? " · abstained" : ""}
                </span>
              </p>
            </section>

            <section className="explain-block reading-block">
              <h2>Explanation &amp; conclusion</h2>
              <MarkdownBody source={conclusion.conclusion_md} />
              {conclusion.adab?.text ? (
                <aside className="adab-note">
                  <h3>Adab</h3>
                  <p>{conclusion.adab.text}</p>
                </aside>
              ) : null}
            </section>

            {conclusion.claims?.length ? (
              <section className="explain-block">
                <h2>Cited claims</h2>
                <ul className="claim-list">
                  {conclusion.claims.map((claim, i) => (
                    <li key={i}>
                      <p>{claim.text}</p>
                      {claim.citation_ids?.length ? (
                        <p className="muted cite-ids">
                          Refs: {claim.citation_ids.join(", ")}
                        </p>
                      ) : null}
                    </li>
                  ))}
                </ul>
              </section>
            ) : null}

            <section className="explain-block">
              <h2>Sources (citations)</h2>
              <p className="muted prose">
                Relevant context I found in the books. Each card shows an English
                translation first, then the Arabic (or source-language) quotation.
              </p>
              {!conclusion.evidence?.length ? (
                <p className="muted">No usable source passages to show.</p>
              ) : (
                <div className="citation-list">
                  {conclusion.evidence.map((ev, i) => (
                    <article key={i} className="citation-card">
                      <header className="citation-meta">
                        <span className="badge">
                          tier {ev.reliability_tier ?? "?"}
                        </span>
                        {ev.hadith_grade ? (
                          <span className="badge">{ev.hadith_grade}</span>
                        ) : null}
                        <span className="badge">{ev.source_scope}</span>
                        {ev.pending_scholar_review ? (
                          <span className="badge">pending review</span>
                        ) : null}
                      </header>
                      <h3 className="citation-title">
                        {ev.title || ev.author || "Source"}
                      </h3>
                      {ev.author && ev.title ? (
                        <p className="muted">{ev.author}</p>
                      ) : null}
                      <p className="muted">
                        {ev.cite_key ?? ev.citation_id}
                        {ev.page ? ` · p. ${ev.page}` : ""}
                      </p>
                      {ev.relevance_note ? (
                        <p className="relevance-note">{ev.relevance_note}</p>
                      ) : null}
                      {ev.gloss_en ? (
                        <div className="excerpt-gloss-block" lang="en" dir="ltr">
                          <p className="excerpt-label">English translation</p>
                          <p className="excerpt-gloss">{ev.gloss_en}</p>
                        </div>
                      ) : null}
                      <div className="excerpt-ar-block">
                        <p className="excerpt-label">Arabic / source quotation</p>
                        <blockquote
                          className="arabic-excerpt"
                          lang="ar"
                          dir="rtl"
                        >
                          {ev.excerpt}
                        </blockquote>
                      </div>
                    </article>
                  ))}
                </div>
              )}
            </section>

            {conclusion.gaps?.length ? (
              <section className="explain-block">
                <h2>Gaps</h2>
                <p className="muted">{conclusion.gaps.join(", ")}</p>
              </section>
            ) : null}

            <section className="explain-block">
              <h2>Confidence breakdown</h2>
              <ul className="breakdown-list muted">
                {Object.entries(conclusion.confidence.breakdown).map(([k, v]) => (
                  <li key={k}>
                    {k.split("_").join(" ")}: {(v as number).toFixed(2)}
                  </li>
                ))}
              </ul>
            </section>
          </>
        ) : null}

        <div className="row page-actions">
          <button
            type="button"
            className="btn-primary"
            onClick={async () => {
              await discardSession(id);
              window.location.href = "/";
            }}
          >
            Discard session
          </button>
          <Link href="/begin" className="btn-ghost">
            New reading
          </Link>
        </div>
        {error ? <p className="error">{error}</p> : null}
      </main>
      <SiteFooter />
    </div>
  );
}
