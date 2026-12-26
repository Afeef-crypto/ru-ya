import Link from "next/link";
import { SiteHeader } from "@/components/SiteHeader";

export default function HomePage() {
  return (
    <div className="landing">
      <div className="landing-plane" aria-hidden />
      <SiteHeader tone="overlay" />
      <section className="landing-hero">
        <p className="landing-brand">Ru-ya</p>
        <h1 className="landing-headline">
          Your dream, read against the Qur&apos;an, the Sunnah and the scholars.
        </h1>
        <p className="landing-support">
          Being bitten by a snake and killing one mean different things. Ru-ya compares what
          happened in your dream with what each source actually says, and shows you the scholar, the
          Arabic, the English and the page. If nothing fits, it says so.
        </p>
        <div className="landing-cta">
          <Link href="/begin" className="btn-primary">
            Begin a reading
          </Link>
          <Link href="/sources" className="btn-ghost">
            See the sources
          </Link>
        </div>
      </section>
    </div>
  );
}
