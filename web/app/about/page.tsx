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
          <h1>What Ru-ya does</h1>
          <p className="lead">
            It compares your dream with the Qur&apos;an, authentic hadith and the scholars, condition by
            condition, and reports what fits with the passage behind it, or says that nothing does.
          </p>
        </header>

        <section className="explain-block">
          <h2>Which sources, and in what order</h2>
          <p className="muted prose">
            Every interpretation is filed under its author and school, in this order: the Qur&apos;an and
            authentic Sunna; Salafi (Athari) scholars, al-Baghawī and Ibn al-Qayyim; other Sunni authors;
            Sufi authors; books whose author is not verified; and, for research only, what Muslim authors
            report from non-Muslims. An answer an interpreter once gave one person is marked as an example and
            never used as your reading. The dream manuals rank below the scholars because Ibn Bāz taught that
            such books may be read but not relied upon. An interpretation the Prophet ﷺ gave of one dream is not automatically the
            meaning of yours.
          </p>
        </section>

        <section className="explain-block">
          <h2>English explanation, Arabic sources</h2>
          <p className="muted prose">
            Each meaning is shown with the exact Arabic sentence it comes from, the book, and the
            page. The quotation is copied from the source by the program, never retyped by the
            language model. Apart from the Qur&apos;an and hadith translations, the English is machine-made and have not been
            reviewed by a scholar.
          </p>
        </section>

        <section className="explain-block">
          <h2>Scholarly possibility, not prophecy</h2>
          <p className="muted prose">
            Classical writers treat interpretation as contingent: conditioned on
            context, often disagreed upon, and never a claim to the unseen. Ru-ya
            does the same. When books disagree it shows both, and when several books repeat one
            older text it counts them as one source.
          </p>
        </section>

        <section className="explain-block">
          <h2>Privacy</h2>
          <p className="muted prose">
            Your dream is held in memory, never written to a database, and deleted within 24 hours or
            as soon as you press delete. To be understood it is sent to a language model through
            OpenRouter, restricted to providers that say they do not keep or train on prompts. If that
            service is unavailable, it may be sent to Google Gemini instead, where it can be read by
            reviewers and used to improve Google&apos;s products. Please leave out names and anything else you would not want to send.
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
