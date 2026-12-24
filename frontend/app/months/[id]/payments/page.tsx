import { BarList, PageHead, Stat } from "@/components/viz";
import { Chip } from "@/components/chip";
import { Banknote, Redo2, Undo2 } from "lucide-react";
import { rupee } from "@/lib/format";
import Link from "next/link";
import { api } from "@/lib/api";
import { can } from "@/lib/roles";
import { PaymentsUpload } from "@/components/uploads";
import { linkBankLine } from "../../../actions";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

export const dynamic = "force-dynamic";

type Line = { book_id: number; invoice_no: string; supplier_name: string; kind: string; rule: string; date: string; amount: string; payment_source: string | null; state: string; overlap: string | null };
type Sheet = {
  period: string; note: string; notes: string[]; payments_loaded: boolean;
  rules: Record<string, { state: string; reason: string }>; lines: Line[]; totals: { reverse: string; reclaim: string }; ageing: { label: string; count: number; unpaid: string }[];
};
type Bank = { id: number; line_date: string; amount: string; narration: string; state: string; suggested_book_id: number | null; suggested_invoice: string | null; linked_by: string | null };

export default async function Payments({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<{ for?: string }> }) {
  const { id } = await params;
  const { for: forPeriod } = await searchParams;
  const res = await api(`/api/months/${id}/payment-worksheet${forPeriod ? `?for_period=${encodeURIComponent(forPeriod)}` : ""}`);
  if (!res.ok) return <main className="page page-narrow"><p>Could not load this worksheet. <Link href={`/months/${id}`} >Back</Link></p></main>;
  const s: Sheet = await res.json();
  const me = await (await api("/api/me")).json();
  const bank: Bank[] = await (await api("/api/bank-lines")).json();
  const unpaid = s.ageing.reduce((n, a) => n + Number(a.unpaid), 0);
  const invoices = s.ageing.reduce((n, a) => n + a.count, 0);
  const rules = [["Payment-period rule", s.rules.rule_37_days], ["Supplier-unpaid rule", s.rules.rule_37a_cutoff]] as const;
  return (
    <main className="page">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0 flex-1 basis-96">
          <PageHead icon={Banknote}>Payment ageing and reversals</PageHead>
          <p className="lede">{s.note}</p>
        </div>
        <form className="flex items-end gap-2">
          <label className="grid gap-1">Look at month<Input type="month" name="for" defaultValue={s.period} className="!mt-0 w-40" /></label>
          <Button variant="outline">Show</Button>
        </form>
      </div>

      <div className="mt-5 grid gap-6 border-t pt-5 sm:grid-cols-3">
        <Stat icon={Banknote} label={`Unpaid, ${invoices} invoices`} value={rupee(String(unpaid))} />
        <Stat icon={Undo2} label="Credit to reverse" value={rupee(s.totals.reverse)} tone={Number(s.totals.reverse) > 0 ? "text-bad" : undefined} />
        <Stat icon={Redo2} label="Credit to reclaim" value={rupee(s.totals.reclaim)} tone={Number(s.totals.reclaim) > 0 ? "text-good" : undefined} />
      </div>

      <dl className="mt-5 flex flex-wrap gap-x-8 gap-y-1 border-t pt-4 text-sm">
        {rules.map(([name, r]) => <div key={name} className="flex gap-2"><dt className="text-muted-foreground">{name}</dt><dd><Chip>{r.state}</Chip></dd></div>)}
      </dl>
      {s.notes.map((n) => <p key={n} className="mt-2 max-w-[75ch] text-sm text-warn">{n}</p>)}

      {invoices > 0 && (
        <section>
          <h2>Unpaid, by age of invoice</h2>
          <div className="mt-3 max-w-2xl"><BarList rows={s.ageing.map((a) => ({ label: `${a.label} (${a.count})`, n: Number(a.unpaid) }))} fmt={(n) => rupee(String(n))} /></div>
        </section>
      )}

      {can(me.role, "executive", "approver") && <section><h2>Load payments</h2><PaymentsUpload /></section>}

      <h2>Reversals and reclaims</h2>
      {s.lines.length === 0 ? <p className="mt-3 border-y py-8 text-center text-muted-foreground">Nothing to reverse or reclaim for this month.</p> : (
        <Table className="min-w-[46rem]">
          <TableHeader><TableRow><TableHead>Date</TableHead><TableHead>Invoice</TableHead><TableHead>Supplier</TableHead><TableHead>What</TableHead><TableHead>Rule</TableHead><TableHead className="text-right">Credit</TableHead><TableHead>State</TableHead></TableRow></TableHeader>
          <TableBody>{s.lines.map((l, i) => (
            <TableRow key={i}>
              <TableCell>{l.date}</TableCell><TableCell className="font-mono text-xs">{l.invoice_no}</TableCell><TableCell>{l.supplier_name}</TableCell>
              <TableCell>{l.kind === "reverse" ? "Reverse" : "Reclaim"}</TableCell>
              <TableCell className="text-xs">{l.rule}{l.overlap ? ` · ${l.overlap}` : ""}{l.payment_source ? <div className="text-muted-foreground">Payment from {l.payment_source}</div> : null}</TableCell>
              <TableCell className="text-right">{rupee(l.amount)}</TableCell><TableCell><Chip>{l.state}</Chip></TableCell>
            </TableRow>))}</TableBody>
        </Table>
      )}

      <h2>Bank lines</h2>
      <p className="text-muted-foreground">A suggested invoice is a lead. Nothing counts as payment until a person links it.</p>
      {bank.length === 0 ? <p className="mt-3 border-y py-8 text-center text-muted-foreground">No bank lines are loaded for this company, so nothing can be linked yet.</p> : (
        <Table>
          <TableHeader><TableRow><TableHead>Date</TableHead><TableHead className="text-right">Amount</TableHead><TableHead>Narration</TableHead><TableHead>Match</TableHead><TableHead>Action</TableHead></TableRow></TableHeader>
          <TableBody>{bank.map((b) => (
            <TableRow key={b.id}>
              <TableCell>{b.line_date}</TableCell><TableCell className="text-right">{rupee(b.amount)}</TableCell><TableCell className="text-xs">{b.narration}</TableCell>
              <TableCell className="text-xs">{b.state === "Linked" ? `Linked by ${b.linked_by}` : b.suggested_invoice ? `Suggested: ${b.suggested_invoice}` : "No suggestion"}</TableCell>
              <TableCell>{b.state !== "Linked" && b.suggested_book_id && (<form action={linkBankLine}><input type="hidden" name="id" value={id} /><input type="hidden" name="line_id" value={b.id} /><input type="hidden" name="book_id" value={b.suggested_book_id} /><Button variant="outline" size="sm">Link to suggested</Button></form>)}</TableCell>
            </TableRow>))}</TableBody>
        </Table>
      )}
    </main>
  );
}
