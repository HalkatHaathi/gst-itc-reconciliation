import { can } from "@/lib/roles";
import { PageHead, Ring, StackBar } from "@/components/viz";
import { Inbox } from "lucide-react";
import { rupee } from "@/lib/format";
import { notFound } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import { bulkAcceptIms, decideIms } from "../../../actions";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Card, CardContent } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Button, buttonVariants } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

export const dynamic = "force-dynamic";

type Item = {
  portal_id: number; invoice_no: string; supplier_name: string; invoice_date: string; doc_type: string; tax: string; status: string;
  recommendation: "accept" | "pending" | null; state: string; reasons: string[]; credit_note: boolean; cannot_pend: boolean | null;
  decision: { decision: string; note: string | null; role: string; by: string; at: string } | null;
};
type View = {
  bulk_allowed: boolean; period: string; note: string; cutoff: { rule: { state: string; reason: string }; date: string | null; planned: string | null }; credit_note_rule: { state: string };
  items: Item[]; summary: { accept: number; pending: number; needs_person: number; credit_notes: number; accept_verified: number; decided: number };
  deemed: { count: number; amount: string; against_recommendation: number; note: string };
};

const REC: Record<string, string> = { accept: "Accept", pending: "Keep pending" };

export default async function Ims({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<{ show?: string }> }) {
  const { id } = await params;
  const { show } = await searchParams;
  const me = await (await api("/api/me")).json();
  const res = await api(`/api/months/${id}/ims`);
  if (!res.ok) notFound();
  const v: View = await res.json();
  const canDecide = can(me.role, "approver");
  const bulk = v.items.filter((i) => i.recommendation === "accept" && i.state === "Verified" && !i.decision).map((i) => i.portal_id);
  const rows = v.items.filter((i) => (show === "credit" ? i.credit_note : show === "open" ? !i.decision : true)).slice(0, 100);
  return (
    <main className="page">
      <PageHead icon={Inbox}>Invoice management decisions</PageHead>
      <p className="lede">{v.note}</p>
      <div className="mt-5 flex flex-wrap items-center gap-8 border-t pt-5">
        <Ring value={v.summary.decided} total={v.items.length} label="decided" tone="text-brand" />
        <div className="min-w-64 flex-1"><StackBar segs={[
          { label: "Recommend accept", n: v.summary.accept, cls: "bg-good" },
          { label: "Recommend keep pending", n: v.summary.pending, cls: "bg-warn" },
          { label: "Needs a person", n: v.summary.needs_person, cls: "bg-bad" },
        ]} /></div>
      </div>

      <Card className="mt-4 "><CardContent>
        <h2 className="font-medium">If nothing more is decided</h2>
        <p className="mt-1">{v.deemed.count} records worth {rupee(v.deemed.amount)} would be treated as accepted{v.cutoff.date ? ` on ${v.cutoff.date}` : ""}; {v.deemed.against_recommendation} of them are not recommended for acceptance.</p>
        <p className="mt-1 text-muted-foreground">Cut-off day: {v.cutoff.rule.state}{v.cutoff.date ? "" : ". No date is shown until a CA verifies it"}.{v.cutoff.planned && ` You plan to finish by ${v.cutoff.planned.split("-").reverse().join("-")}.`} Credit notes kept pending: {v.credit_note_rule.state}. {v.deemed.note}</p>
      </CardContent></Card>

      <p className="mt-4 text-sm">{v.summary.accept} recommended accept ({v.summary.accept_verified} verified), {v.summary.pending} keep pending, {v.summary.needs_person} need a person, {v.summary.credit_notes} credit notes, {v.summary.decided} decided.</p>
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
      <nav className="flex flex-wrap gap-2 text-sm">
        {[["", "All"], ["open", "Not yet decided"], ["credit", "Credit notes"]].map(([k, label]) => (
          <Link key={k} href={`/months/${id}/ims${k ? `?show=${k}` : ""}`} className={buttonVariants({ variant: ((show ?? "") === k) ? "secondary" : "outline", size: "sm" })} aria-current={(show ?? "") === k ? "true" : undefined}>{label}</Link>))}
      </nav>
      {canDecide && !v.bulk_allowed && <span className="text-sm text-muted-foreground">Your policy: review every record one at a time.</span>}
      {canDecide && v.bulk_allowed && bulk.length > 0 && (
        <form action={bulkAcceptIms}>
          <input type="hidden" name="id" value={id} /><input type="hidden" name="ids" value={JSON.stringify(bulk)} />
          <Button size="sm">Accept all {bulk.length} verified matches</Button>
        </form>
      )}
      </div>
      {!canDecide && <p className="muted mt-3">Only an Approver can record decisions.</p>}

      <Table >
        <TableHeader ><TableRow><TableHead>Record</TableHead><TableHead className="text-right">Credit</TableHead><TableHead>Recommendation</TableHead><TableHead>Why</TableHead><TableHead>Decision</TableHead></TableRow></TableHeader>
        <TableBody>{rows.map((i) => (
          <TableRow key={i.portal_id} >
            <TableCell><span className="font-mono text-xs">{i.invoice_no}</span><div className="text-xs">{i.supplier_name} · {i.invoice_date}</div>
              {i.credit_note && <div className="mt-1 text-xs font-medium text-warn">Credit note{i.cannot_pend ? ": cannot be kept pending" : i.cannot_pend === null ? ": may not be keepable pending (needs CA)" : ""}</div>}</TableCell>
            <TableCell className="text-right">{rupee(i.tax)}</TableCell>
            <TableCell>{i.recommendation ? REC[i.recommendation] : "A person must decide"}<div className="muted text-xs">{i.state}</div></TableCell>
            <TableCell className="text-xs">{i.reasons.map((r) => <div key={r}>{r}</div>)}</TableCell>
            <TableCell className="text-xs">
              {i.decision ? <>{REC[i.decision.decision] ?? (i.decision.decision === "reject" ? "Reject" : i.decision.decision)} by {i.decision.by} ({i.decision.role}){i.decision.note ? `: ${i.decision.note}` : ""}</> : canDecide ? (
                <form action={decideIms} className="flex flex-col gap-2">
                  <input type="hidden" name="id" value={id} /><input type="hidden" name="portal_id" value={i.portal_id} />
                  <Input name="note" aria-label="Reason, needed if against the recommendation" placeholder="Reason, if disagreeing" />
                  <div className="flex flex-wrap gap-1">
                    <Button variant="outline" size="sm" name="decision" value="accept">Accept</Button>
                    <Button variant="outline" size="sm" name="decision" value="reject">Reject</Button>
                    {!i.cannot_pend && <Button variant="outline" size="sm" name="decision" value="pending">Keep pending</Button>}
                  </div>
                </form>) : "Not decided"}
            </TableCell>
          </TableRow>))}</TableBody>
      </Table>
      {v.items.length > 100 && <p className="muted text-xs mt-2">Showing the first 100 of the list.</p>}
    </main>
  );
}
