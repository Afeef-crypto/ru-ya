"use client";

import { FormEvent, useState } from "react";
import Link from "next/link";
import { SiteHeader } from "@/components/SiteHeader";
import { SiteFooter } from "@/components/SiteFooter";
import { API_BASE } from "@/lib/api-types";

export default function SourcesPage() {
  const [status, setStatus] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function onUpload(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);
    setStatus(null);
    const form = e.currentTarget;
    const data = new FormData(form);
    try {
      const res = await fetch(`${API_BASE}/user-sources`, {
        method: "POST",
        body: data,
      });
      if (!res.ok) throw new Error(await res.text());
      const json = await res.json();
      setStatus(
        `Uploaded: ${json.filename} (${json.status}, ${json.chunk_count} chunks)`,
      );
      form.reset();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    }
  }

  return (
    <div className="page-shell">
      <SiteHeader />
      <main className="page-main">
        <header className="page-intro">
          <p className="eyebrow">Optional</p>
          <h1>Private sources</h1>
          <p className="lead">
            TXT uploads stay scoped to your user id and never enter the curated index.
            They cannot outrank tier‑1 taxonomy hadith.
          </p>
        </header>

        <form className="intake-form" onSubmit={onUpload}>
          <fieldset>
            <legend>Owner user id</legend>
            <input type="text" name="owner_user_id" defaultValue="anonymous" />
          </fieldset>
          <fieldset>
            <legend>Authority preference</legend>
            <select name="authority_preference" defaultValue="informational">
              <option value="informational">Informational (cannot outrank curated)</option>
              <option value="preferred_overlay">Preferred overlay (still below tier‑1)</option>
            </select>
          </fieldset>
          <fieldset>
            <legend>Text file</legend>
            <input type="file" name="file" accept=".txt,text/plain" required />
          </fieldset>
          <div className="row page-actions">
            <button type="submit" className="btn-primary">
              Upload
            </button>
            <Link href="/begin" className="btn-ghost">
              Back to begin
            </Link>
          </div>
        </form>
        {status ? <p className="muted">{status}</p> : null}
        {error ? <p className="error">{error}</p> : null}
      </main>
      <SiteFooter />
    </div>
  );
}
