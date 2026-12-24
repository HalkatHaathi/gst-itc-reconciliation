import { PageHead, Ring, StackBar } from "@/components/viz";
import { BookOpen, ExternalLink, ListChecks, ScrollText } from "lucide-react";
import Link from "next/link";
import { api } from "@/lib/api";
import { Chip } from "@/components/chip";
import { copyRule, resolveRule } from "../actions";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/native-select";

export const dynamic = "force-dynamic";

type Rule = {
  id: number; key: string; description: string; value: unknown; state: string; reason: string; check_by: string;
  effective_from: string; effective_to: string | null; source_url: string; source_note: string;
  verified_by: string | null; verified_at: string | null; verified_source: string | null;
};

// State is always shown as a word, never colour alone.
const Badge = ({ s }: { s: string }) => <Chip>{s}</Chip>;

export default async function Rules({ searchParams }: { searchParams: Promise<{ said?: string }> }) {
  const { said } = await searchParams;
  const me = await (await api("/api/me")).json();
  const rules: Rule[] = await (await api("/api/rules")).json();
  const queue = rules.filter((r) => r.state !== "Verified");
  const standard = rules.filter((r) => r.state === "Standard rule").length;
  const isCA = me.role === "ca";
  const clients: { id: number; name: string; gstin: string | null }[] = isCA ? (await (await api("/api/companies")).json()).filter((c: { role: string; current: boolean }) => c.role === "ca" && !c.current) : [];
  const states = Object.entries(rules.reduce<Record<string, number>>((a, r) => ({ ...a, [r.state]: (a[r.state] ?? 0) + 1 }), {}));

  return (
    <main className="page">
      <PageHead icon={BookOpen}>Rules and verification</PageHead>
      <p className="lede">
        Law values live here, not in code. A standard rule is the same for every business: its value was read from the official text and is used straight away, but no CA has checked it. Anything marked Needs CA is held back until a CA settles it. What a CA records here applies to this company only.
      </p>

      <div className="mt-6 flex flex-wrap items-center gap-8 border-t pt-6">
        <Ring value={rules.length - queue.length + standard} total={rules.length} label="in use" tone="text-good" />
        <div className="min-w-64 flex-1"><StackBar segs={states.map(([label, n]) => ({ label, n, cls: label === "Verified" ? "bg-good" : label === "Standard rule" ? "bg-brand" : label === "Needs CA" ? "bg-bad" : "bg-warn" }))} /></div>
      </div>

      {said && <p role="status" className="mt-4 font-medium">{said}</p>}
      <h2 className="flex items-center gap-2"><ListChecks className="size-5 text-brand" aria-hidden />Waiting for a check ({queue.length})</h2>
      <ul className="mt-3 border-t">
        {queue.map((r) => (
          <li key={r.id} className="border-b py-5">
            <div className="flex items-center gap-3"><Badge s={r.state} /><strong>{r.description}</strong></div>
            <p className="mt-2 text-sm">{r.reason}</p>
            <p className="muted mt-1">
              Must be checked by: {r.check_by === "ca" ? "a CA" : r.check_by} · Look at: <a href={r.source_url} rel="noreferrer" target="_blank" className="break-all">{r.source_url}<ExternalLink className="ml-1 inline size-3" aria-hidden /></a> ({r.source_note})
            </p>
            {isCA ? (
              <form action={resolveRule} className="mt-3 flex flex-wrap items-end gap-3 text-sm">
                <input type="hidden" name="id" value={r.id} />
                <label className="flex flex-col">Outcome
                  <NativeSelect name="outcome"><option value="confirmed">Confirmed</option><option value="revised">Revised</option><option value="rejected">Rejected (not law / not applicable)</option></NativeSelect>
                </label>
                <label className="flex flex-col">Source you checked
                  <Input name="source_checked" className="w-72 rounded border border-border px-2 py-1" placeholder="Document, section or page" />
                </label>
                <label className="flex flex-col">New value (if revised)
                  <Input name="new_value" className="w-48" />
                </label>
                <label className="flex flex-col">Note
                  <Input name="note" className="w-48" />
                </label>
                <Button>Record</Button>
              </form>
            ) : <p className="muted mt-3">Only a CA can record the outcome.</p>}
          </li>
        ))}
      </ul>
      {queue.length === 0 && <p className="muted mt-3">Nothing waiting.</p>}

      <h2 className="flex items-center gap-2"><ScrollText className="size-5 text-brand" aria-hidden />All rules</h2>
      <Table >
        <TableHeader ><TableRow><TableHead>Rule</TableHead><TableHead>State</TableHead><TableHead>Value</TableHead><TableHead>Effective from</TableHead><TableHead>Verified by</TableHead></TableRow></TableHeader>
        <TableBody>
          {rules.map((r) => (
            <TableRow key={r.id} >
              <TableCell>{r.description}<div className="font-mono text-xs text-muted-foreground">{r.key}</div></TableCell>
              <TableCell><Badge s={r.state} /></TableCell>
              <TableCell className="font-mono text-xs">{r.value === null ? "not set" : JSON.stringify(r.value)}</TableCell>
              <TableCell>{r.effective_from}</TableCell>
              <TableCell className="text-xs">{r.verified_by ? `${r.verified_by}, ${r.verified_at?.slice(0, 10)}: ${r.verified_source}` : ""}
                {r.state === "Verified" && clients.length > 0 && <form action={copyRule} className="mt-2 grid gap-1"><input type="hidden" name="id" value={r.id} />
                  <span className="font-medium">Also apply to</span>
                  {clients.map((c) => <label key={c.id} className="flex items-center gap-2"><input type="checkbox" name="company" value={c.id} />{c.name}</label>)}
                  <Button size="sm" variant="outline" className="justify-self-start">Apply</Button></form>}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </main>
  );
}
