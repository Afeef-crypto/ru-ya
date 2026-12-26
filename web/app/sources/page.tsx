"use client";

import { useEffect, useState } from "react";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import { getSources } from "@/lib/api";
import type { SourceInfo, SourceList } from "@/lib/api-types";

export default function SourcesPage() {
  const [list, setList] = useState<SourceList | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getSources()
      .then(setList)
      .catch((e) => setError(e instanceof Error ? e.message : "Could not load the sources"));
  }, []);

  const ranks = [...new Set(list?.sources.map((s) => s.rank))];

  return (
    <div className="page-shell">
      <SiteHeader />
      <main className="page-main page-main-wide">
        <header className="page-intro">
          <p className="eyebrow">Sources</p>
          <h1>Who Ru-ya reads, and in what order</h1>
          <p className="lead">
            {list ? `${list.total.toLocaleString("en")} interpretations, each` : "Each interpretation is"} filed
            under its scholar and school. A lower rank is always shown, but it enters the summary of your
            reading only if it fits more of your dream than the ranks above it.
          </p>
        </header>

        {!list && !error ? <p className="muted" role="status">Loading the sources…</p> : null}
        {error ? <p className="error" role="alert">{error}</p> : null}

        {ranks.map((rank) => {
          const mine = list!.sources.filter((s) => s.rank === rank);
          return (
            <section key={rank} className={`school school-${mine[0].school}`} aria-labelledby={`rank-${rank}`}>
              <h2 id={`rank-${rank}`} className="school-heading">
                Rank {rank} · {mine[0].school_label}
              </h2>
              {mine.map((s) => (
                <Source key={s.book_id} source={s} />
              ))}
            </section>
          );
        })}

        {list ? (
          <section className="explain-block">
            <h2>What the ranking rests on</h2>
            <p className="muted prose">
              Asked about dream books, Ibn Bāz answered that there is no harm in reading them but that they
              are not relied on; the evidences are (
              <a href={list.ranking_basis} target="_blank" rel="noreferrer">
                his answer, in Arabic
              </a>
              ). So revelation comes first, then scholars working from it, then the dream manuals. The order
              among the manuals is Ru-ya&apos;s own judgement. &ldquo;Salafi&rdquo; is a modern name, used here for
              scholars of the Atharī creed. What these books report from non-Muslim interpreters has been
              left out.
            </p>
          </section>
        ) : null}
      </main>
      <SiteFooter />
    </div>
  );
}

function Source({ source: s }: { source: SourceInfo }) {
  return (
    <article className="citation-card">
      <header className="citation-head">
        <strong>{s.author_en}</strong>
        {s.died_hijri ? <span className="muted">d. {s.died_hijri} AH</span> : null}
      </header>
      {s.title_en !== s.author_en ? (
        <p className="source-title">
          <cite>{s.title_en}</cite>{" "}
          <span lang="ar" dir="rtl">
            {s.title}
          </span>
        </p>
      ) : null}
      <p>{amount(s)}</p>
      {s.attribution_note || s.author_note ? (
        <p className="muted">
          {s.attribution_note} {s.author_note}
        </p>
      ) : null}
      {s.reported.length && s.school !== "revelation" ? (
        <p className="muted">
          Often quotes: {s.reported.map((r) => `${r.who} (${r.interpretations})`).join("; ")}.
        </p>
      ) : null}
      <p className="muted citation-source">
        {s.edition ? `Edition: ${s.edition}. ` : ""}
        {s.source_url ? (
          <a href={s.source_url} target="_blank" rel="noreferrer">
            Digital text
          </a>
        ) : null}
        {s.license ? ` · ${s.license}` : ""}
      </p>
    </article>
  );
}

function amount(s: SourceInfo): string {
  if (!s.interpretations) return "Not read yet, so nothing from it can appear in a reading.";
  const symbols = s.symbols === 1 ? "one symbol" : `${s.symbols.toLocaleString("en")} symbols`;
  const n = `${s.interpretations.toLocaleString("en")} interpretations of ${symbols}`;
  return s.examples
    ? `${n}. ${s.examples.toLocaleString("en")} of them are answers given to one person, shown only as examples.`
    : `${n}.`;
}
