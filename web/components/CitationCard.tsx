import type { Citation } from "@/lib/api-types";

const MARK = { met: "✓", contradicted: "✗", unknown: "?" } as const;
const SPOKEN = { met: "Fits your dream", contradicted: "Does not fit", unknown: "Not known" } as const;

/** One interpretation: whose it is, what it says, why it fits, and the exact Arabic and English behind it. */
export function CitationCard({ citation: c }: { citation: Citation }) {
  const revelation = c.school === "revelation";
  return (
    <article className="citation-card" id={c.rule_id}>
      <header className="citation-head">
        <strong>{c.author_en}</strong>
        <span className="badge">Rank {c.reliability_tier}</span>
        {c.one_dreamer ? <span className="badge badge-example">Example, not a meaning</span> : null}
        {c.reported_from ? (
          <span className="reported">
            {revelation ? "Interpreted by" : "Reporting from"} {c.reported_from}
          </span>
        ) : null}
      </header>
      <h4 className="citation-title">
        {c.one_dreamer ? "Told to one dreamer: " : ""}
        {c.meaning}
      </h4>
      {c.conditions.length ? (
        <ul className="conditions">
          {c.conditions.map((cond) => (
            <li key={cond.text} className={`condition condition-${cond.status}`}>
              <span aria-hidden>{MARK[cond.status]}</span>
              <span>
                <span className="sr-only">{SPOKEN[cond.status]}: </span>
                {cond.text}
                {cond.because ? <span className="muted"> · you said “{cond.because}”</span> : null}
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="muted conditions">A general meaning. The source sets no condition for it.</p>
      )}
      {c.caution ? <p className="notice">{c.caution}</p> : null}
      <figure className="quotation">
        <blockquote className="arabic-excerpt" lang="ar" dir="rtl">
          {c.quote}
        </blockquote>
        {c.quote_en ? (
          <blockquote className="quote-en">
            {c.quote_en}
            {c.machine_translated ? <span className="muted"> (machine translation)</span> : null}
          </blockquote>
        ) : (
          <p className="muted quote-en">English is not available right now. The Arabic above is the source.</p>
        )}
        <figcaption>
          <Reference citation={c} />
        </figcaption>
      </figure>
      {!revelation && (c.edition || c.author_note || c.attribution_note) ? (
        <details className="citation-source">
          <summary>About this source</summary>
          {c.edition ? <p className="muted">Edition cited: {c.edition}.</p> : null}
          <p className="muted">
            {c.attribution_note} {c.author_note}
          </p>
        </details>
      ) : null}
    </article>
  );
}

function Reference({ citation: c }: { citation: Citation }) {
  return (
    <>
      <span className="reference-label">Reference</span>{" "}
      {c.url ? (
        <a href={c.url} target="_blank" rel="noreferrer">
          {c.locator}
        </a>
      ) : c.school === "revelation" ? (
        c.locator
      ) : (
        <>
          {c.author_en}, <cite>{c.title_en}</cite>
          {c.locator ? `, ${c.locator}` : ""}
        </>
      )}
      {c.evidence ? ` · citing ${c.evidence}` : ""}
    </>
  );
}

/** Interpretations grouped under the school they belong to, highest rank first. */
export function CitationsBySchool({ citations }: { citations: Citation[] }) {
  const schools = [...new Set(citations.map((c) => c.school))];
  return schools.map((school) => {
    const mine = citations.filter((c) => c.school === school);
    return (
      <section key={school} className={`school school-${school}`}>
        <h3 className="school-heading">{mine[0].school_label}</h3>
        {mine.map((c) => (
          <CitationCard key={c.rule_id} citation={c} />
        ))}
      </section>
    );
  });
}
