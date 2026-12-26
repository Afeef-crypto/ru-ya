"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { API_BASE } from "@/lib/api-types";

type Book = {
  id: string;
  title: string;
  collection: string;
  tier: number;
  author: string | null;
  size_bytes: number;
  topic_tags: string[];
};

type Job = {
  id: string;
  book_id: string;
  title: string;
  status: "queued" | "running" | "completed" | "failed" | "cancelled";
  tier: number;
  result?: {
    rules?: number;
    failed_passages?: number;
    pages_extracted?: number;
    used_ocr?: boolean;
  };
  progress?: {
    stage?: string;
    message?: string;
    pages_done?: number;
    pages_total?: number;
    current_page?: number;
  };
  error?: string | null;
};

export default function IngestPortalPage() {
  const [books, setBooks] = useState<Book[]>([]);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [jobs, setJobs] = useState<Job[]>([]);
  const [filter, setFilter] = useState("");
  const [collection, setCollection] = useState<string>("all");
  const [mode, setMode] = useState<"sequential" | "parallel">("sequential");
  const [enableOcr, setEnableOcr] = useState(true);
  const [maxPages, setMaxPages] = useState<string>("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadBooks = useCallback(async () => {
    const res = await fetch(`${API_BASE}/ingest/books`);
    if (!res.ok) throw new Error(await res.text());
    const data = await res.json();
    setBooks(data.books ?? []);
  }, []);

  const loadJobs = useCallback(async () => {
    const res = await fetch(`${API_BASE}/ingest/jobs`);
    if (!res.ok) return;
    const data = await res.json();
    setJobs(data.jobs ?? []);
  }, []);

  useEffect(() => {
    loadBooks().catch((e) =>
      setError(e instanceof Error ? e.message : "Failed to load books"),
    );
    loadJobs();
  }, [loadBooks, loadJobs]);

  useEffect(() => {
    const active = jobs.some(
      (j) => j.status === "queued" || j.status === "running",
    );
    if (!active) return;
    const id = window.setInterval(() => {
      loadJobs();
    }, 2000);
    return () => window.clearInterval(id);
  }, [jobs, loadJobs]);

  const collections = useMemo(() => {
    return Array.from(new Set(books.map((b) => b.collection))).sort();
  }, [books]);

  const visible = useMemo(() => {
    return books.filter((b) => {
      if (collection !== "all" && b.collection !== collection) return false;
      if (!filter.trim()) return true;
      const q = filter.toLowerCase();
      return (
        b.title.toLowerCase().includes(q) ||
        (b.author ?? "").toLowerCase().includes(q) ||
        b.collection.toLowerCase().includes(q)
      );
    });
  }, [books, collection, filter]);

  function toggle(id: string) {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  function selectVisible() {
    setSelected(new Set(visible.map((b) => b.id)));
  }

  function clearSelected() {
    setSelected(new Set());
  }

  async function enqueue() {
    if (!selected.size) return;
    setBusy(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/ingest/jobs`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          book_ids: Array.from(selected),
          mode,
          enable_ocr: enableOcr,
          max_pages: maxPages ? Number(maxPages) : null,
        }),
      });
      if (!res.ok) throw new Error(await res.text());
      clearSelected();
      await loadJobs();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Enqueue failed");
    } finally {
      setBusy(false);
    }
  }

  async function cancelActive() {
    setBusy(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/ingest/jobs/cancel-active`, {
        method: "POST",
      });
      if (!res.ok) throw new Error(await res.text());
      await loadJobs();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Cancel failed");
    } finally {
      setBusy(false);
    }
  }

  const hasActive = jobs.some(
    (j) => j.status === "queued" || j.status === "running",
  );

  return (
    <main className="ingest-main">
      <header className="ingest-header">
        <div>
          <p className="eyebrow">Admin</p>
          <h1>Ingest portal</h1>
          <p className="lead">
            Select curated books, queue them sequentially or in parallel, and
            watch each book go from page text to checked rules.
          </p>
        </div>
        <a className="ghost-link" href="/begin">
          ← Begin reading
        </a>
      </header>

      <section className="panel controls">
        <div className="controls-grid">
          <label>
            Filter
            <input
              type="text"
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
              placeholder="Author, title, collection…"
            />
          </label>
          <label>
            Collection
            <select
              value={collection}
              onChange={(e) => setCollection(e.target.value)}
            >
              <option value="all">All collections</option>
              {collections.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </label>
          <label>
            Queue mode
            <select
              value={mode}
              onChange={(e) =>
                setMode(e.target.value as "sequential" | "parallel")
              }
            >
              <option value="sequential">One after another</option>
              <option value="parallel">Simultaneous</option>
            </select>
          </label>
          <label>
            Max pages (optional)
            <input
              type="number"
              min={1}
              value={maxPages}
              onChange={(e) => setMaxPages(e.target.value)}
              placeholder="All pages"
            />
          </label>
        </div>
        <label className="check">
          <input
            type="checkbox"
            checked={enableOcr}
            onChange={(e) => setEnableOcr(e.target.checked)}
          />
          Enable OCR for scanned Arabic PDFs
        </label>
        <div className="row">
          <button type="button" className="ghost" onClick={selectVisible}>
            Select visible ({visible.length})
          </button>
          <button type="button" className="ghost" onClick={clearSelected}>
            Clear
          </button>
          <button
            type="button"
            onClick={enqueue}
            disabled={busy || selected.size === 0}
          >
            {busy ? "Queueing…" : `Ingest selected (${selected.size})`}
          </button>
          <button
            type="button"
            className="ghost"
            onClick={cancelActive}
            disabled={busy || !hasActive}
          >
            Stop queue
          </button>
        </div>
        {error ? <p className="error">{error}</p> : null}
      </section>

      <section className="panel">
        <h2>Books</h2>
        <div className="book-list">
          {visible.map((book) => (
            <label key={book.id} className="book-row">
              <input
                type="checkbox"
                checked={selected.has(book.id)}
                onChange={() => toggle(book.id)}
              />
              <span className="book-main">
                <strong>{book.title}</strong>
                <span className="muted">
                  {book.author ?? "Unknown author"} · {book.collection}
                </span>
              </span>
              <span className="badge">tier {book.tier}</span>
              <span className="badge">
                {(book.size_bytes / (1024 * 1024)).toFixed(1)} MB
              </span>
            </label>
          ))}
          {!visible.length ? (
            <p className="muted">No books match this filter.</p>
          ) : null}
        </div>
      </section>

      <section className="panel">
        <h2>Job queue</h2>
        {!jobs.length ? (
          <p className="muted">No ingest jobs yet.</p>
        ) : (
          <div className="job-list">
            {jobs
              .slice()
              .reverse()
              .map((job) => (
                <div key={job.id} className="job-row">
                  <span className={`status status-${job.status}`}>
                    {job.status}
                  </span>
                  <div className="book-main">
                    <strong>{job.title}</strong>
                    <span className="muted">
                      {job.result?.rules != null
                        ? `${job.result.rules} rules · ${job.result.pages_extracted ?? "?"} pages`
                        : job.error ||
                          job.progress?.message ||
                          (job.status === "running"
                            ? "working…"
                            : job.status === "queued"
                              ? "queued…"
                              : "…")}
                      {job.progress?.pages_total
                        ? ` · ${job.progress.pages_done ?? 0}/${job.progress.pages_total}`
                        : ""}
                      {job.result?.used_ocr ? " · OCR" : ""}
                      {job.result?.failed_passages
                        ? ` · ${job.result.failed_passages} passages failed`
                        : ""}
                    </span>
                  </div>
                </div>
              ))}
          </div>
        )}
      </section>
    </main>
  );
}
