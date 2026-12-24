import { PageHead } from "@/components/viz";
import { FileSpreadsheet } from "lucide-react";
import { rupee } from "@/lib/format";
import Link from "next/link";
import { api } from "@/lib/api";
import { signPartD } from "../../../actions";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Card, CardContent } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Button } from "@/components/ui/button";

export const dynamic = "force-dynamic";

type W = {
  period: string; note: string; notes: string[]; queue: string[]; rules: Record<string, { state: string }>;
  mixed_use: { what: string; basis: string; amount: string; state: string }[]; mixed_use_total: string;
  state_split: { book_id: number; invoice_no: string; supplier_name: string; problem: string; tax: string }[];
  no_buyer_gstin: { book_id: number; invoice_no: string; supplier_name: string; tax: string; action: string }[];
  branches: { recipient_gstin: string; state: string | null; invoices: number; tax: string; isd_note: string }[];
  signoff: { by: string; at: string; changed_since: boolean; had_needs_ca: string[] } | null;
};

export default async function PartD({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const res = await api(`/api/months/${id}/eligibility-d`);
  if (!res.ok) {
    const why = (await res.json().catch(() => ({}))).detail;
    return <main className="page page-narrow"><Link href={`/months/${id}`} className="text-sm">Back</Link><p className="mt-4">{why ?? "Could not load this page."}</p></main>;
  }
  const w: W = await res.json();
  return (
    <main className="page">
      <PageHead icon={FileSpreadsheet}>Mixed use, branches and buyer checks</PageHead>
      <p className="lede">{w.note}</p>
      {w.notes.map((n) => <p key={n} className="mt-2 text-sm text-warn">{n}</p>)}
      {w.queue.length > 0 && <p className="mt-2 text-sm">Waiting for the CA: {w.queue.join(", ")}.</p>}

      <h2>Mixed-use reversal: {rupee(w.mixed_use_total)}</h2>
      <Table><TableHeader><TableRow><TableHead>What</TableHead><TableHead>Basis</TableHead><TableHead className="text-right">Amount</TableHead><TableHead>State</TableHead></TableRow></TableHeader><TableBody>{w.mixed_use.map((l, i) => <TableRow key={i} ><TableCell>{l.what}</TableCell><TableCell className="text-xs">{l.basis}</TableCell><TableCell className="text-right">{rupee(l.amount)}</TableCell><TableCell className="text-xs">{l.state}</TableCell></TableRow>)}</TableBody></Table>

      <h2>Wrong tax for the states ({w.state_split.length})</h2>
      <Table><TableHeader><TableRow><TableHead>Invoice</TableHead><TableHead>Supplier</TableHead><TableHead>Problem</TableHead><TableHead className="text-right">Tax</TableHead></TableRow></TableHeader><TableBody>{w.state_split.map((l) => <TableRow key={l.book_id} ><TableCell className="py-1 font-mono text-xs">{l.invoice_no}</TableCell><TableCell>{l.supplier_name}</TableCell><TableCell>{l.problem}</TableCell><TableCell className="text-right">{rupee(l.tax)}</TableCell></TableRow>)}</TableBody></Table>

      <h2>No buyer GSTIN on the invoice ({w.no_buyer_gstin.length})</h2>
      <Table><TableHeader><TableRow><TableHead>Invoice</TableHead><TableHead>Supplier</TableHead><TableHead className="text-right">Tax</TableHead><TableHead>What to do</TableHead></TableRow></TableHeader><TableBody>{w.no_buyer_gstin.map((l) => <TableRow key={l.book_id} ><TableCell className="py-1 font-mono text-xs">{l.invoice_no}</TableCell><TableCell>{l.supplier_name}</TableCell><TableCell className="text-right">{rupee(l.tax)}</TableCell><TableCell className="text-xs">{l.action}</TableCell></TableRow>)}</TableBody></Table>

      <h2>Branch invoices</h2>
      <Table><TableHeader><TableRow><TableHead>Branch GSTIN</TableHead><TableHead>Invoices</TableHead><TableHead className="text-right">Tax</TableHead><TableHead>Note</TableHead></TableRow></TableHeader><TableBody>{w.branches.map((b) => <TableRow key={b.recipient_gstin} ><TableCell className="py-1 font-mono text-xs">{b.recipient_gstin}</TableCell><TableCell>{b.invoices} invoices</TableCell><TableCell className="text-right">{rupee(b.tax)}</TableCell><TableCell className="text-xs">{b.isd_note}</TableCell></TableRow>)}</TableBody></Table>

      <Card className="mt-4 "><CardContent>
        {w.signoff ? <p>Signed by {w.signoff.by} at {w.signoff.at}.{w.signoff.changed_since ? " The worksheet has changed since." : ""}{w.signoff.had_needs_ca.length ? ` It was signed while these were still waiting for the CA: ${w.signoff.had_needs_ca.join(", ")}.` : ""}</p> : <p>Not signed yet.</p>}
        <form action={signPartD} className="mt-2"><input type="hidden" name="id" value={id} /><Button variant="outline" size="sm">Sign this worksheet (Approver)</Button></form>
      </CardContent></Card>
    </main>
  );
}
