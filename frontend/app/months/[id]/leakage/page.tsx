import { can } from "@/lib/roles";
import { PageHead } from "@/components/viz";
import { Coins, ReceiptText, ShieldCheck, TriangleAlert } from "lucide-react";
import { rupee } from "@/lib/format";
import { notFound } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import { rollCarry } from "../../../actions";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Button } from "@/components/ui/button";
import { BarList, Ring, Stat } from "@/components/viz";
import { OUTSIDE } from "@/components/owner-home";

export const dynamic = "force-dynamic";

type Rule = { key: string; state: string; reason: string };
type Inv = { book_id: number; invoice_no: string; invoice_date: string; status: string; claimed: string; supported: string; excess: string; reason: string };
type Guard = { period: string; claimed: string; supported: string; excess: string; unclaimed_on_portal: string; invoices: Inv[]; threshold_rule: Rule; flag: boolean | null; flag_note: string; note: string; own_level: number | null; own_flag: boolean | null };
type Leak = { as_of: string; total: string; safe: string | null; outside: Record<string, { amount: string; count: number; stuck: boolean }>; deadline_rule: Rule; buckets: { label: string; count: number; amount: string }[]; lapsed: { count: number; amount: string } | null; due_within_30_days: { count: number; amount: string } | null };
type Carry = { items: { book_id: number; invoice_no: string; origin_period: string; last_period: string; months_carried: number; amount: string; deadline: string | null; days_left: number | null }[]; resolved: number };

export default async function Leakage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const me = await (await api("/api/me")).json();
  const [g, l, c] = await Promise.all([api(`/api/months/${id}/guard`), api(`/api/months/${id}/leakage`), api("/api/carry-forward")]);
  if (!g.ok) notFound();
  if (!l.ok) return <main className="page"><PageHead icon={Coins}>Credit at risk</PageHead><p className="lede">{(await l.json().catch(() => ({}))).detail ?? "This month could not be shown. Try again."}</p></main>;
  const guard: Guard = await g.json(), leak: Leak = await l.json(), carry: Carry = await c.json();
  const canRoll = can(me.role, "executive", "approver");
  return (
    <main className="page">
      <PageHead icon={Coins}>Credit at risk</PageHead>
      <p className="lede">Credit from this month that is stuck but can still be claimed, and how long is left. The figures are the same as on the home page.</p>

      <section className="mt-8">
        <h2>This month&apos;s credit</h2>
        <div className="mt-4 flex flex-wrap items-center gap-x-10 gap-y-4">
          <Stat icon={ShieldCheck} label="Safe to claim" value={leak.safe === null ? "Not known yet" : rupee(leak.safe)} />
          <Stat icon={TriangleAlert} label="At risk" value={leak.safe === null ? "Not known yet" : rupee(leak.total)} tone={leak.safe !== null && Number(leak.total) > 0 ? "text-bad" : undefined} />
        </div>
        <Table className="mt-3">
          <TableHeader><TableRow><TableHead>Not in the safe figure</TableHead><TableHead className="text-right">Invoices</TableHead><TableHead className="text-right">Amount</TableHead><TableHead className="pl-6">Can it still be claimed?</TableHead></TableRow></TableHeader>
          <TableBody>{OUTSIDE.filter(([k]) => leak.outside[k].count).map(([k, label]) => <TableRow key={k}><TableCell>{label}</TableCell><TableCell className="text-right">{leak.outside[k].count}</TableCell><TableCell className="text-right">{rupee(leak.outside[k].amount)}</TableCell><TableCell className="pl-6">{leak.outside[k].stuck ? "Yes, at risk" : "No"}</TableCell></TableRow>)}</TableBody>
        </Table>
      </section>

      <section className="mt-10">
        <h2>Claim check: books against the portal</h2>
        <p className="mt-2 text-sm">{guard.note}</p>
        <div className="mt-4 flex flex-wrap items-center gap-x-10 gap-y-4">
          <Ring value={Number(guard.supported)} total={Number(guard.claimed)} label="supported" tone="text-brand" />
          <Stat icon={ReceiptText} label="Books would claim" value={rupee(guard.claimed)} />
          <Stat icon={ShieldCheck} label="Portal supports" value={rupee(guard.supported)} />
          <Stat icon={TriangleAlert} label="Excess" value={rupee(guard.excess)} tone={Number(guard.excess) > 0 ? "text-bad" : undefined} />
        </div>
        <p className="mt-2 text-sm">Books would claim <strong>{rupee(guard.claimed)}</strong>; the portal supports <strong>{rupee(guard.supported)}</strong>; the excess is <strong>{rupee(guard.excess)}</strong>. The portal also lists {rupee(guard.unclaimed_on_portal)} of credit the books do not have.</p>
        <p className="mt-2 text-sm">Flag level: {guard.threshold_rule.state}{guard.flag === null ? `. ${guard.flag_note}` : guard.flag ? ". This excess is above the verified level." : ". This excess is within the verified level."}</p>
        {guard.own_level !== null && <p className={`mt-2 text-sm ${guard.own_flag ? "font-medium text-bad" : ""}`}>Your policy level is {rupee(guard.own_level)}: the excess is {guard.own_flag ? "above" : "within"} it.</p>}
        <Table className="[&_td]:px-4 [&_th]:px-4">
          <TableHeader ><TableRow><TableHead>Invoice</TableHead><TableHead>Date</TableHead><TableHead className="text-right">Claimed</TableHead><TableHead className="text-right">Supported</TableHead><TableHead className="text-right">Excess</TableHead><TableHead>Why</TableHead></TableRow></TableHeader>
          <TableBody>{guard.invoices.slice(0, 50).map((i) => (
            <TableRow key={i.book_id} ><TableCell className="py-2 font-mono text-xs">{i.invoice_no}</TableCell><TableCell className="whitespace-nowrap">{i.invoice_date}</TableCell><TableCell className="text-right">{rupee(i.claimed)}</TableCell><TableCell className="text-right">{rupee(i.supported)}</TableCell><TableCell className="text-right">{rupee(i.excess)}</TableCell><TableCell className="text-xs">{i.reason}</TableCell></TableRow>))}</TableBody>
        </Table>
        {guard.invoices.length > 50 && <p className="muted text-xs mt-2">Showing the 50 largest of {guard.invoices.length}.</p>}
      </section>

      <section className="mt-10">
        <h2>Age of the credit at risk, and the claim deadline</h2>
        <p className="mt-2 text-sm">Deadline rule: <strong>{leak.deadline_rule.state}</strong>{leak.deadline_rule.reason ? `. ${leak.deadline_rule.reason}` : ""}. {leak.lapsed ? `Past the deadline: ${leak.lapsed.count} invoices, ${rupee(leak.lapsed.amount)}. Due within 30 days: ${leak.due_within_30_days?.count} invoices, ${rupee(leak.due_within_30_days?.amount ?? "0")}.` : "No deadline or countdown is shown until a CA verifies the rule."}</p>
        <div className="mt-4 max-w-xl"><BarList rows={leak.buckets.map((b) => ({ label: b.label, n: Number(b.amount) }))} fmt={(n) => rupee(String(n))} /></div>
        <Table className="mt-3 text-left text-sm">
          <TableHeader ><TableRow><TableHead>Age</TableHead><TableHead className="text-right">Invoices</TableHead><TableHead className="pl-6 text-right">Credit at risk</TableHead></TableRow></TableHeader>
          <TableBody>{leak.buckets.map((b) => <TableRow key={b.label} ><TableCell>{b.label}</TableCell><TableCell className="text-right">{b.count}</TableCell><TableCell className="pl-6 text-right">{rupee(b.amount)}</TableCell></TableRow>)}</TableBody>
          <tfoot><TableRow><TableCell className="pt-2 font-medium">Total</TableCell><TableCell /><TableCell className="pl-6 pt-2 text-right font-medium">{rupee(leak.total)}</TableCell></TableRow></tfoot>
        </Table>
      </section>

      <section className="mt-10">
        <h2>Carried forward</h2>
        <p className="mt-2 text-sm">Items stay under the month they first appeared in. They come from the claim check above, so credit that is not allowed can be among them. {carry.resolved} resolved so far.</p>
        {canRoll && <form action={rollCarry} className="mt-3"><input type="hidden" name="id" value={id} /><Button>Carry this month forward</Button></form>}
        <Table >
          <TableHeader ><TableRow><TableHead>Invoice</TableHead><TableHead>First seen</TableHead><TableHead>Months carried</TableHead><TableHead className="text-right">Amount</TableHead><TableHead className="text-right">Days left</TableHead></TableRow></TableHeader>
          <TableBody>{carry.items.slice(0, 50).map((i) => <TableRow key={i.book_id} ><TableCell className="py-2 font-mono text-xs">{i.invoice_no}</TableCell><TableCell>{i.origin_period}</TableCell><TableCell>{i.months_carried}</TableCell><TableCell className="text-right">{rupee(i.amount)}</TableCell><TableCell className="text-right">{i.days_left ?? "needs CA"}</TableCell></TableRow>)}</TableBody>
        </Table>
        {carry.items.length === 0 && <p className="muted mt-3">Nothing carried yet.</p>}
      </section>
    </main>
  );
}
