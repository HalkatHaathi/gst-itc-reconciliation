"use client";
import { useState } from "react";
import { settleBills } from "@/app/actions";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/native-select";

const HOW: [string, string, string[]][] = [
  ["accept", "Accept the lower amount", ["mismatched", "mismatch_in_period"]], ["carry", "Carry to next month", ["only_in_books", "mismatched", "only_on_portal"]],
  ["not_claiming", "Do not claim it", ["only_in_books", "mismatched", "mismatch_in_period"]], ["not_ours", "Not our bill", ["only_on_portal"]],
];

// The ticks sit in the table and belong to this form through their form attribute.
export function SettleBar({ status, back }: { status?: string; back: string }) {
  const how = HOW.filter(([, , on]) => !status || on.includes(status));
  const [pick, setPick] = useState(status ? how[0]?.[0] ?? "" : "carry");
  const [n, setN] = useState(0);
  const boxes = () => [...document.querySelectorAll<HTMLInputElement>('input[form="settle"][name="bill"]')];
  const count = () => setN(boxes().filter((b) => b.checked).length);
  const why = pick === "not_claiming" || pick === "not_ours";
  if (!how.length) return null;
  return (
    <form id="settle" action={settleBills} onChange={count} ref={(el) => { if (el) document.addEventListener("change", count); return () => document.removeEventListener("change", count); }}
      className="mt-5 flex flex-wrap items-end gap-3 border-y bg-muted/50 px-3 py-3 text-sm">
      <input type="hidden" name="back" value={back} />
      <Button type="button" variant="outline" size="sm" onClick={() => { const all = boxes(), on = all.some((b) => !b.checked); all.forEach((b) => { b.checked = on; }); count(); }}>{n ? `${n} ticked` : "Tick all"}</Button>
      <label className="grid gap-1">What to do with them<NativeSelect name="resolution" value={pick} onChange={(e) => setPick(e.target.value)} className="w-56">{how.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</NativeSelect></label>
      <label className="grid min-w-48 flex-1 gap-1">{why ? "Why (needed)" : "Note (optional)"}<Input name="note" required={why} maxLength={1000} /></label>
      <Button size="sm" disabled={!n}>Settle</Button>
    </form>
  );
}
