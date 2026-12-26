import Link from "next/link";

export function SiteFooter() {
  return (
    <footer className="site-footer">
      <p>
        Ru-ya reports what its sources say. It is not a prediction and not a fatwa. A private,
        non-commercial research project.
      </p>
      <div className="footer-links">
        <Link href="/about">About</Link>
        <Link href="/begin">Begin</Link>
        <Link href="/sources">Sources</Link>
        <Link href="/ingest">Add books</Link>
      </div>
    </footer>
  );
}
