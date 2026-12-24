import { PageHead } from "@/components/viz";
import { BadgeCheck } from "lucide-react";
import { rupee } from "@/lib/format";
import { notFound } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import { confirmMapping, runEligibility } from "../../../actions";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/native-select";

export const dynamic = "force-dynamic";

type Item = {
  book_id: number; invoice_no: string; ledger: string; narration: string | null; category: string | null; category_source: string; p: number | null; outcome: string; amount: string;
  rule_state: string; state: string; citation: { quote: string; title: string; section_ref: string | null } | null; reasons: string[];
};
type View = {
  period: string; note: string; rule: { key: string; state: string; reason: string; as_of: string };
  summary: { outcome: string; category_source: string; n: number; amount: string }[]; items: Item[];
};
const OUTCOME: Record<string, string> = { blocked: "Blocked", not_blocked: "Not blocked", unconfirmed: "Cannot conclude yet", needs_category: "Category needed", needs_person: "A person must check" };

export default async function Eligibility({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const me = await (await api("/api/me")).json();
  const res = await api(`/api/months/${id}/eligibility?limit=100`);
  if (!res.ok) notFound();
  const v: View = await res.json();
  const maps = await (await api("/api/eligibility/mappings")).json();
  const cats: string[] = Object.keys(maps.categories);
  return (
    <main className="page">
      <PageHead icon={BadgeCheck}>Eligibility: blocked credit</PageHead>
      <p className="lede">{v.note}</p>
      <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
      <p className="min-w-0 flex-1 basis-80 text-sm">Blocked-credit list: <strong>{v.rule.state}</strong>. {v.rule.state === "Verified" || v.rule.state === "Standard rule" ? "" : v.rule.reason + " Until a CA verifies it, no result below can say a credit is blocked."}</p>
      <form action={runEligibility}><input type="hidden" name="id" value={id} /><Button size="sm">Run for this month</Button></form>
      </div>

      {v.summary.length > 0 && (
        <Table className="mt-5 text-sm"><TableHeader className="text-left text-muted-foreground"><TableRow><TableHead>Result</TableHead><TableHead>Category from</TableHead><TableHead className="pr-6 text-right">Invoices</TableHead><TableHead className="text-right">Credit at stake</TableHead></TableRow></TableHeader>
          <TableBody>{v.summary.map((s) => <TableRow key={s.outcome + s.category_source}><TableCell>{OUTCOME[s.outcome] ?? s.outcome}</TableCell><TableCell>{s.category_source}</TableCell><TableCell className="pr-6 text-right">{s.n}</TableCell><TableCell className="text-right">{rupee(s.amount)}</TableCell></TableRow>)}</TableBody></Table>
      )}

      <h2>Confirm a ledger's category</h2>
      <p className="muted">A confirmed mapping beats any model proposal for every invoice in that ledger.</p>
      <form action={confirmMapping} className="mt-2 flex flex-wrap gap-2 text-sm">
        <input type="hidden" name="id" value={id} />
        <Input name="ledger" required placeholder="Ledger name" />
        <NativeSelect name="category">{cats.map((c) => <option key={c}>{c}</option>)}</NativeSelect>
        <Input name="note" placeholder="Note" />
        <Button variant="outline" size="sm">Confirm</Button>
      </form>
      <ul className="muted text-xs mt-2">{maps.confirmed.map((m: { ledger: string; category: string; set_by: string }) => <li key={m.ledger}>{m.ledger} → {m.category} ({m.set_by})</li>)}</ul>

      <Table >
        <TableHeader ><TableRow><TableHead>Invoice</TableHead><TableHead>Ledger and narration</TableHead><TableHead>Category</TableHead><TableHead>Result</TableHead><TableHead className="text-right">Credit, state</TableHead></TableRow></TableHeader>
        <TableBody>{v.items.map((i) => (
          <TableRow key={i.book_id} >
            <TableCell className="py-2 font-mono text-xs">{i.invoice_no}</TableCell>
            <TableCell className="text-xs">{i.ledger}{i.narration ? ` · ${i.narration}` : ""}</TableCell>
            <TableCell className="text-xs">{i.category}<div className="muted">{i.category_source}{i.p != null ? ` · ${(i.p * 100).toFixed(0)}%` : ""}</div></TableCell>
            <TableCell>{OUTCOME[i.outcome] ?? i.outcome}<div className="text-xs text-muted-foreground">{i.reasons.map((r) => <div key={r}>{r}</div>)}{i.citation && <div className="mt-1 italic">“{i.citation.quote}” ({i.citation.title}{i.citation.section_ref ? `, ${i.citation.section_ref}` : ""})</div>}</div></TableCell>
            <TableCell className="text-right">{rupee(i.amount)}<div className="muted text-xs">{i.state}</div></TableCell>
          </TableRow>))}</TableBody>
      </Table>
      {me.role === "executive" && <p className="mt-3 text-xs text-muted-foreground">Showing the 100 largest credits.</p>}
    </main>
  );
}
