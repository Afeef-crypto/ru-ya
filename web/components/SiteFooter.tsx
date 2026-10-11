import Link from "next/link";

export function SiteFooter() {
  return (
    <footer className="site-footer">
      <p>
        Ru-ya offers scholarly possibilities with citations — not prophecy, not certainty,
        and not a fatwa.
      </p>
      <div className="footer-links">
        <Link href="/about">About</Link>
        <Link href="/begin">Begin</Link>
        <Link href="/sources">Private sources</Link>
        <Link href="/ingest">Ingest (admin)</Link>
      </div>
    </footer>
  );
}
