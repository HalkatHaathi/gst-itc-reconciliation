import { can } from "@/lib/roles";
import { PageHead, Ring, StackBar } from "@/components/viz";
import { GitCompare } from "lucide-react";
import { notFound } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import { confirmPairs, decide, undoDecision } from "../../../actions";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Button } from "@/components/ui/button";
import { deltaLines, inr } from "@/lib/format";

export const dynamic = "force-dynamic";

type Side = { gstin: string; invoice_no: string; invoice_date: string; taxable: string; tax: string };
type Item = {
  id: number; plain: boolean; state: string; tier: string; score: number; reviewed_by: string | null; supplier_name: string;
  book: Side; portal: Side; evidence: { reason: string; candidates: number; deltas: Record<string, string>; date_delta_days: number };
};

const TIER: Record<string, string> = {
  normalised_number: "Number matches after tidying", value_date: "Same amount and date, different number", gstin_fix: "GSTIN one character off",
};

export default async function Review({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<{ done?: string; err?: string }> }) {
  const { id } = await params;
  const { done, err } = await searchParams;
  const me = await (await api("/api/me")).json();
  const res = await api(`/api/months/${id}/review-queue`);
  if (!res.ok) notFound();
  const { counts, metrics, items }: { counts: Record<string, number>; metrics: Record<string, number | null>; items: Item[] } = await res.json();
  const canDecide = can(me.role, "executive", "approver");
  const plain = items.filter((i) => i.plain);

  return (
    <main className="page">
      <PageHead icon={GitCompare}>Review pairs</PageHead>
      <p className="muted mt-1">
        Likely matches the exact rules could not make. For each one, compare the two sides and confirm or reject. Nothing is paired until a person confirms it; a rejected pair is not proposed again. Undo brings the two buttons back.
      </p>
      <div className="mt-5 flex flex-wrap items-center gap-8 border-t pt-5">
        <Ring value={(counts.confirmed ?? 0) + (counts.rejected ?? 0)} total={(counts.pending ?? 0) + (counts.confirmed ?? 0) + (counts.rejected ?? 0)} label="decided" tone="text-brand" />
        <div className="min-w-64 flex-1"><StackBar segs={[
          { label: "Confirmed", n: counts.confirmed ?? 0, cls: "bg-good" },
          { label: "Rejected", n: counts.rejected ?? 0, cls: "bg-foreground/40" },
          { label: "To decide", n: counts.pending ?? 0, cls: "bg-warn" },
        ]} /></div>
      </div>
      <p className="mt-4 flex flex-wrap gap-x-5 gap-y-1 text-sm">
        <span><strong className="tabular-nums text-warn">{counts.pending}</strong> to decide</span>
        <span><strong className="tabular-nums text-good">{counts.confirmed}</strong> confirmed</span>
        <span><strong className="tabular-nums">{counts.rejected}</strong> rejected</span>
        <span className="text-muted-foreground">Per 1,000 invoices: {metrics.queue_size_per_1000_invoices ?? "n/a"} proposed · {metrics.human_change_rate === null ? "none decided yet" : `${Math.round(Number(metrics.human_change_rate) * 100)}% rejected`}</span>
      </p>
      {done && <p role="status" className="mt-4 text-sm font-medium text-good">{done}</p>}
      {err && <p role="alert" className="mt-4 text-sm font-medium text-bad">{err}</p>}
      {canDecide && plain.length > 1 && (
        <form id="plain" action={confirmPairs} className="mt-5 flex flex-wrap items-center justify-between gap-3 border-y bg-muted/50 px-3 py-3 text-sm">
          <input type="hidden" name="id" value={id} />
          <p className="max-w-[62ch]">{plain.length} of these differ only in how the bill number is written: same supplier, same amounts, one candidate each. They are ticked below. Untick any you doubt.</p>
          <Button size="sm">Confirm the ticked ones</Button>
        </form>
      )}
      {items.length > 0 && (
      <Table>
        <TableHeader >
          <TableRow><TableHead>Why proposed, and what differs</TableHead><TableHead>Supplier</TableHead><TableHead>Books</TableHead><TableHead>Portal</TableHead><TableHead>Decision</TableHead></TableRow>
        </TableHeader>
        <TableBody>
          {items.map((i) => (
            <TableRow key={i.id} >
              <TableCell>{canDecide && i.plain && plain.length > 1 && <input type="checkbox" form="plain" name="pair" value={i.id} defaultChecked aria-label={`Confirm ${i.supplier_name}, bill ${i.book.invoice_no}`} className="mr-2 size-4 align-middle" />}{TIER[i.tier] ?? i.tier}<div className="text-xs text-muted-foreground" title="Higher means a closer match">Match score {i.score.toFixed(2)}</div>
              <div className="mt-1 text-xs">
                {Object.keys(i.evidence.deltas).length ? deltaLines(i.evidence.deltas).map((l) => <div key={l}>{l}</div>) : "Amounts equal"}
                {i.evidence.date_delta_days !== 0 && <div>Dates {Math.abs(i.evidence.date_delta_days)} days apart</div>}
              </div>{i.evidence.candidates > 1 && <div className="text-xs font-medium text-warn">{i.evidence.candidates} candidates: check which one</div>}</TableCell>
              <TableCell>{i.supplier_name}<div className="font-mono text-xs">{i.book.gstin}{i.portal.gstin !== i.book.gstin && ` / ${i.portal.gstin}`}</div></TableCell>
              <TableCell className="font-mono text-[13px]">{i.book.invoice_no}<div className="text-xs">{i.book.invoice_date}<br />₹{inr(i.book.taxable)}</div></TableCell>
              <TableCell className="font-mono text-[13px]">{i.portal.invoice_no}<div className="text-xs">{i.portal.invoice_date}<br />₹{inr(i.portal.taxable)}</div></TableCell>
              <TableCell>
                {i.state !== "pending" ? (
                  <div className="grid justify-items-start gap-2">
                    <span><span className="capitalize">{i.state}</span> by {i.reviewed_by}</span>
                    {canDecide && <form action={undoDecision}><input type="hidden" name="proposal" value={i.id} /><input type="hidden" name="id" value={id} /><Button variant="outline" size="sm">Undo</Button></form>}
                  </div>
                ) : canDecide ? (
                  <div className="flex flex-wrap gap-2">
                    {(["confirm", "reject"] as const).map((d) => (
                      <form key={d} action={decide}>
                        <input type="hidden" name="proposal" value={i.id} /><input type="hidden" name="id" value={id} />
                        <input type="hidden" name="decision" value={d} />
                        <Button variant={d === "confirm" ? "default" : "outline"} size="sm" className="capitalize">{d}</Button>
                      </form>
                    ))}
                  </div>
                ) : <span className="muted">Awaiting review</span>}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      )}
      {items.length === 0 && <p className="mt-8 text-center text-muted-foreground">Nothing to review. No likely matches were found.</p>}
    </main>
  );
}
