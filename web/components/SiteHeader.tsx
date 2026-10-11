import Link from "next/link";

export function SiteHeader({
  tone = "default",
}: {
  tone?: "default" | "overlay";
}) {
  return (
    <header className={`site-header ${tone === "overlay" ? "site-header-overlay" : ""}`}>
      <Link href="/" className="brand-mark">
        Ru-ya
      </Link>
      <nav className="site-nav" aria-label="Primary">
        <Link href="/begin">Begin</Link>
        <Link href="/about">About</Link>
        <Link href="/sources">Private sources</Link>
      </nav>
    </header>
  );
}
