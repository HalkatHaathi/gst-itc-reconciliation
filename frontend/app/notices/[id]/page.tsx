import { ArrowLeft, CalendarRange, FileCheck2, FileText, Link2, PenLine, ReceiptText, ScrollText } from "lucide-react";
import Link from "next/link";
import { Chip } from "@/components/chip";
import { BarList, PageHead, Stat } from "@/components/viz";
import { periodLabel, rupee } from "@/lib/format";
import { api } from "@/lib/api";
import { noticeStep, linkExhibit } from "../../actions";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { NativeSelect } from "@/components/ui/native-select";

export const dynamic = "force-dynamic";

type M = { period: string; claimed: string; supported: string; excess: string; unclaimed: string };
type I = { book_id: number; invoice_no: string; gstin: string; excess: string; belongs_to: string; what: string };

export default async function Notice({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<{ error?: string }> }) {
  const { id } = await params;
  const { error } = await searchParams;
  const res = await api(`/api/notices/${id}`);
  if (!res.ok) return <main className="page page-narrow"><p>Not found. <Link href="/notices" >Back</Link></p></main>;
  const n: { drafts: boolean; type: string; period: string; head: string; countdown: string; overdue: boolean; deadline_source: string; stated_excess: string | null; months: M[]; total: Record<string, string> | null; invoices: I[]; gaps: string[]; recomputed: boolean } = await res.json();
  const er = await api(`/api/notices/${id}/evidence`);
  const ev: { invoices: { book_id: number; invoice_no: string; exhibits: { kind: string; state: string; source: string; ref: string }[]; missing: string[] }[]; gaps: { invoice_no: string; label: string; why: string }[]; note: string } | null = er.ok ? await er.json() : null;
  const rr = await api(`/api/notices/${id}/reply`);
  const drafts: { id: number; body: string; state: string; problems: string[]; marked_by: string | null; citations: { title: string }[]; no_citations: boolean }[] = rr.ok ? await rr.json() : [];
  const last = drafts[drafts.length - 1];
  return (
    <main className="page">
      <Link href="/notices" className="mb-3 inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground"><ArrowLeft className="size-4" aria-hidden />All notices</Link>
      <PageHead icon={FileText} lede={`Deadline source: ${n.deadline_source}${n.stated_excess ? `. Excess stated in the notice: ${rupee(n.stated_excess)}` : ""}`}>{n.type} for {periodLabel(n.period)} ({n.head === "total" ? "Total" : n.head.toUpperCase()})</PageHead>
      <p className={`mt-3 text-sm font-medium ${n.overdue ? "text-bad" : ""}`}>{n.countdown}</p>
      {n.total && (
        <div className="mt-4 flex flex-wrap gap-x-14 gap-y-6 border-y py-8">
          <Stat icon={ReceiptText} label="Claimed" value={rupee(n.total.claimed)} />
          <Stat icon={FileCheck2} label="Supported by the portal" value={rupee(n.total.supported)} />
          <Stat icon={CalendarRange} label="Excess" value={rupee(n.total.excess)} tone="text-bad" />
          <Stat icon={ScrollText} label="Net of unclaimed credit" value={rupee(n.total.net_excess)} />
        </div>
      )}
      {n.gaps.length > 0 && <p className="mt-2 text-sm">Months with no data, listed and not guessed: {n.gaps.join(", ")}</p>}
      <h2 className="flex items-center gap-2"><CalendarRange className="size-5 text-brand" aria-hidden />Claimed against the portal, month by month</h2>
      {n.months.filter((m) => Number(m.excess) > 0).length > 1 && <div className="mb-6 max-w-2xl"><BarList fmt={rupee} rows={n.months.map((m) => ({ label: periodLabel(m.period), n: Math.max(0, Number(m.excess)) }))} /></div>}
      <Table ><TableHeader ><TableRow><TableHead>Month</TableHead><TableHead className="text-right tabular-nums">Claimed</TableHead><TableHead className="text-right tabular-nums">Supported</TableHead><TableHead className="text-right tabular-nums">Excess</TableHead><TableHead className="text-right tabular-nums">Offered, not claimed</TableHead></TableRow></TableHeader>
        <TableBody>{n.months.map((m) => (<TableRow key={m.period} ><TableCell>{periodLabel(m.period)}</TableCell><TableCell className="text-right tabular-nums">{rupee(m.claimed)}</TableCell><TableCell className="text-right tabular-nums">{rupee(m.supported)}</TableCell><TableCell className="text-right tabular-nums">{rupee(m.excess)}</TableCell><TableCell className="text-right tabular-nums">{rupee(m.unclaimed)}</TableCell></TableRow>))}
          {n.total && <TableRow className="font-medium"><TableCell>All months</TableCell><TableCell className="text-right tabular-nums">{rupee(n.total.claimed)}</TableCell><TableCell className="text-right tabular-nums">{rupee(n.total.supported)}</TableCell><TableCell className="text-right tabular-nums">{rupee(n.total.excess)}</TableCell><TableCell className="text-right tabular-nums">{rupee(n.total.unclaimed_on_portal)}</TableCell></TableRow>}</TableBody></Table>
      <h2 className="flex items-center gap-2"><ReceiptText className="size-5 text-brand" aria-hidden />Invoices that explain the excess in {periodLabel(n.period)}</h2>
      <Table ><TableHeader ><TableRow><TableHead>Invoice</TableHead><TableHead>Supplier GSTIN</TableHead><TableHead className="text-right tabular-nums">Excess</TableHead><TableHead>Belongs to</TableHead><TableHead>What it is</TableHead></TableRow></TableHeader>
        <TableBody>{n.invoices.map((i) => (<TableRow key={i.book_id} ><TableCell>{i.invoice_no}</TableCell><TableCell className="font-mono text-xs">{i.gstin}</TableCell><TableCell className="text-right tabular-nums">{rupee(i.excess)}</TableCell><TableCell>{periodLabel(i.belongs_to)}</TableCell><TableCell className="whitespace-normal text-xs">{i.what}</TableCell></TableRow>))}</TableBody></Table>
      {error && <Alert className="mt-3"><AlertDescription>{error}</AlertDescription></Alert>}
      {ev && (<>
        <h2 className="flex items-center gap-2"><Link2 className="size-5 text-brand" aria-hidden />Evidence pack</h2>
        <p className="muted">{ev.note} <a  href={`/notices/${id}/evidence`}>Download the folder (zip)</a></p>
        {ev.invoices.map((i) => (
          <div key={i.book_id} className="border-b py-4">
            <div className="font-medium">{i.invoice_no}</div>
            <ul className="mt-2 space-y-1.5 text-xs">{i.exhibits.map((e, k) => (
              <li key={k}>{e.kind === "gstr2b_row" ? "GSTR-2B row" : e.kind.replace("_", " ")}: <Chip tone={e.state === "Verified" ? "good" : "open"}>{e.state}</Chip> · {e.source} · <span className="font-mono">{e.ref}</span>
                {e.state !== "Verified" && e.kind !== "gstr2b_row" && (<form action={linkExhibit} className="ml-2 inline"><input type="hidden" name="id" value={id} /><input type="hidden" name="book_id" value={i.book_id} /><input type="hidden" name="kind" value={e.kind} /><input type="hidden" name="ref" value={e.ref} /><Button variant="outline" size="sm">Link it</Button></form>)}</li>))}
              {i.missing.length > 0 && <li className="text-bad">Missing: {i.missing.map((m) => m.replace("_", " ")).join(", ")}</li>}</ul>
            <form action={linkExhibit} className="mt-3 flex max-w-2xl flex-wrap gap-2 text-xs sm:flex-nowrap"><input type="hidden" name="id" value={id} /><input type="hidden" name="book_id" value={i.book_id} />
              <NativeSelect name="kind" aria-label="Exhibit type" className="sm:w-48 sm:shrink-0"><option value="receipt">Receipt record</option><option value="delivery">Delivery proof</option><option value="tax_invoice">Tax invoice</option><option value="payment">Payment</option></NativeSelect>
              <Input name="ref" aria-label="Document reference" required placeholder="Document reference" /><Button variant="outline" size="sm">Link an exhibit</Button></form>
          </div>))}
        <p className="mt-2 text-xs">{ev.gaps.length} gaps across {ev.invoices.length} invoices.</p>
      </>)}
      <h2 className="flex items-center gap-2"><ScrollText className="size-5 text-brand" aria-hidden />Notice text</h2>
      <form action={noticeStep}><input type="hidden" name="id" value={id} /><input type="hidden" name="act" value="text" />
        <Textarea name="text" aria-label="Notice text" className="mb-2 max-w-3xl" rows={4} placeholder="Paste the typed text of the notice. A scan or photo is not read here." />
        <Button variant="outline" size="sm" className="block">Read the text</Button></form>
      {!n.drafts ? <><p className="mt-6 max-w-[78ch] font-medium">A demand notice is answered by a CA or a lawyer. Give them the figures above and the evidence pack; no reply is drafted here.</p>
        <form action={noticeStep} className="mt-1"><input type="hidden" name="id" value={id} /><Button variant="outline" size="sm" name="act" value="recompute">Recompute</Button></form></> : <>
      <h2 className="flex items-center gap-2"><PenLine className="size-5 text-brand" aria-hidden />Draft reply</h2>
      <p className="muted">States recomputed facts and cites the law corpus; it never predicts an outcome. A CA or Approver marks it ready. Nothing is filed or sent from here.</p>
      <form action={noticeStep} className="mt-1 flex gap-2"><input type="hidden" name="id" value={id} />
        <Button variant="outline" size="sm" name="act" value="recompute">Recompute</Button>
        <Button variant="outline" size="sm" name="act" value="draft">{last ? "Draft again" : "Draft a reply"}</Button></form>
      {last && (
        <form action={noticeStep} className="mt-2"><input type="hidden" name="id" value={id} /><input type="hidden" name="rid" value={last.id} />
          <Textarea name="body" aria-label="Draft reply" className="max-w-3xl" defaultValue={last.body} rows={16} />
          <p className="mt-1 text-xs">State: <strong>{last.state}</strong>{last.marked_by ? ` · marked by ${last.marked_by}` : ""} · {last.no_citations ? "no legal references were found in the corpus" : `${last.citations.length} references`} · {last.problems.length ? `checks failing: ${last.problems.join(", ")}` : "checks passed"}</p>
          <div className="mt-1 flex gap-2"><Button variant="outline" size="sm" name="act" value="edit">Save edit</Button><Button variant="outline" size="sm" name="act" value="ready">Mark ready (CA or Approver)</Button></div>
        </form>)}</>}
      <p className="mt-4 text-xs text-muted-foreground">Arithmetic from your books and the portal copy you loaded. Not legal advice; nothing is filed, replied to or sent.</p>
    </main>
  );
}
