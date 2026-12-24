"use client";
import { useState, useTransition } from "react";
import { uploadNotice } from "@/app/actions";
import { Button } from "@/components/ui/button";

type Row = { name: string; ok: boolean; text: string };

// Files go one at a time, so a big batch stays under the request size limit and one bad file does not stop the rest.
export function NoticeUpload() {
  const [busy, start] = useTransition();
  const [rows, setRows] = useState<Row[]>([]);
  const send = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const files = new FormData(e.currentTarget).getAll("files") as File[];
    start(async () => {
      setRows([]);
      for (const file of files) {
        const f = new FormData();
        f.set("file", file);
        let r: Omit<Row, "name">;
        try { r = await uploadNotice(f); } catch { r = { ok: false, text: "Did not go through. Check it is under 8 MB and try again." }; }
        setRows((was) => [...was, { name: file.name, ...r }]);
      }
    });
  };
  return (
    <form onSubmit={send} className="grid gap-3 text-sm">
      <label className="grid gap-1.5">One or more PDFs <input type="file" name="files" accept="application/pdf" multiple required className="block w-full cursor-pointer rounded-[4px] border border-dashed border-input bg-card p-3 text-muted-foreground" /></label>
      <div><Button disabled={busy}>{busy ? "Reading…" : "Upload notices"}</Button></div>
      <ul role="status" className="grid gap-1">{rows.map((r, n) => <li key={n} className={r.ok ? "text-good" : "text-bad"}><span className="font-medium [overflow-wrap:anywhere]">{r.name}</span>: {r.text}</li>)}</ul>
      <p className="text-xs text-muted-foreground">A scanned PDF with no text cannot be read. Each notice is recorded against total tax.</p>
    </form>
  );
}
