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
          Dreams read against classical sources — cited, or withheld.
        </h1>
        <p className="landing-support">
          Being bitten by a snake and killing one mean different things. Ru-ya compares what
          happened in your dream with what each book actually says, and shows you the Arabic.
        </p>
        <div className="landing-cta">
          <Link href="/begin" className="btn-primary">
            Continue
          </Link>
        </div>
      </section>
    </div>
  );
}
