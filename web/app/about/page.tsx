import Link from "next/link";
import type { Metadata } from "next";
import { SiteHeader } from "@/components/SiteHeader";
import { SiteFooter } from "@/components/SiteFooter";

export const metadata: Metadata = {
  title: "About",
};

export default function AboutPage() {
  return (
    <div className="page-shell">
      <SiteHeader />
      <main className="page-main">
        <header className="page-intro">
          <p className="eyebrow">About</p>
          <h1>What Ru-ya intends to deliver</h1>
          <p className="lead">
            A cite-or-abstain assistant for Islamic dream reading: structured intake,
            hybrid retrieval over curated books, verification, and a confidence-aware
            conclusion.
          </p>
        </header>

        <section className="explain-block">
          <h2>English explanation, Arabic sources</h2>
          <p className="muted prose">
            The user-facing explanation and conclusion are written in English so the
            reading is clear. Supporting evidence is shown as Arabic (and bilingual)
            excerpts — book, author, and passage — with a short English gloss so you
            can see the relevant context that was found.
          </p>
        </section>

        <section className="explain-block">
          <h2>Scholarly possibility, not prophecy</h2>
          <p className="muted prose">
            Classical writers treat interpretation as contingent: conditioned on
            context, often disagreed upon, and never a claim to the unseen. Ru-ya
            mirrors that posture. Low evidence → abstain. Sensitive themes → careful
            wording or refusal where policy requires it.
          </p>
        </section>

        <section className="explain-block">
          <h2>Privacy</h2>
          <p className="muted prose">
            Dreams are not retained by default. You can discard a session at any time.
            Optional private text uploads stay scoped to you and never enter the
            curated index.
          </p>
        </section>

        <div className="row page-actions">
          <Link href="/begin" className="btn-primary">
            Continue to begin
          </Link>
          <Link href="/" className="btn-ghost">
            Home
          </Link>
        </div>
      </main>
      <SiteFooter />
    </div>
  );
}
