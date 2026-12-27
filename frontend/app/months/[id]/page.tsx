import { can } from "@/lib/roles";
import { PageHead } from "@/components/viz";
import { TriangleAlert } from "lucide-react";
import { notFound } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import { Chip } from "@/components/chip";
import { StackBar } from "@/components/viz";
import { deltaLines, inr, periodLabel, rupee } from "@/lib/format";
import { cn } from "@/lib/utils";
import { assignBill, decideExplanation, fixBook, removeBook, runExplain, runMatching, settleBills } from "../../actions";
import { SettleBar } from "@/components/settle-bar";
import { NativeSelect } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { Input } from "@/components/ui/input";
import { Popup } from "@/components/popup";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Button, buttonVariants } from "@/components/ui/button";

export const dynamic = "force-dynamic";

const SAYS: Record<string, string> = { filed: "already filed on", will_file: "will file by", not_ours: "this is not our bill" };

type Item = {
  side: "book" | "portal"; id: number; status: string; duplicate: boolean; features: Record<string, unknown>;
  supplier_name: string; gstin: string; invoice_no: string; invoice_date: string; taxable: string; tax: string; doc_type: string;
  partner_invoice_no: string | null; partner_taxable: string | null; partner_tax: string | null;
  igst?: string; cgst?: string; sgst?: string; partner_period: string | null;
  supplier_says: { answer: string; filed_on: string | null; as_filed: string | null; note: string | null } | null;
  settled: boolean; needs_work: boolean; resolution: string | null; note: string | null; resolved_by: string | null; vendor_note: string | null;
  assignee: number | null; assignee_email: string | null; due_on: string | null; comments: { by: string; at: string; body: string }[];
};
type Person = { user_id: number; email: string };
type Why = { id: number; book_id: number; cause: string; label: string; action: string; queue: string; queue_reason: string; evidence: string[]; supplied: Record<string, string>;
  narration: { reason: string; next_action: string; model_version: string } | null; opinion: { status: string; reason?: string; why?: string } | null;
  state: string; final_cause: string | null; final_action: string | null; reviewed_by: string | null };
type Old = { side: string; id: number; month_id: number; period: string; status: string; supplier_name: string; invoice_no: string; waiting: string; note: string | null; assignee_email: string | null };
type Summary = Record<string, number>;

const LABEL: Record<string, string> = {
  reconciled: "Reconciled", mismatched: "Mismatched", only_in_books: "Only in books",
  only_on_portal: "Only on portal", mismatch_in_period: "In another month",
};
const DONE: Record<string, string> = { carry: "Carried to next month", accept: "Lower amount accepted", not_claiming: "Not claiming", not_ours: "Not our bill" };

export default async function Exceptions({
  params, searchParams,
}: { params: Promise<{ id: string }>; searchParams: Promise<{ status?: string; side?: string; err?: string; mine?: string; judge?: string }> }) {
  const { id } = await params;
  const { status, side, err, mine, judge } = await searchParams;
  const me = await (await api("/api/me")).json();
  const q = new URLSearchParams();
  if (status) q.set("status", status);
  if (side) q.set("side", side);
  const res = await api(`/api/months/${id}/exceptions?${q}`);
  if (!res.ok) notFound();
  const { summary, open, items: all }: { summary: Summary; open: number; items: Item[] } = await res.json();
  const team: Person[] = await (await api("/api/team")).json();
  const old: { items: Old[]; tax: string } = await (await api(`/api/months/${id}/carried`)).json();
  const whyRes = await api(`/api/months/${id}/explanations`);
  const why = new Map<number, Why>((whyRes.ok ? ((await whyRes.json()) as Why[]) : []).map((w) => [w.book_id, w]));
  const causes: { cause: string }[] = await (await api("/api/causes")).json();
  // The app could not settle on a cause by itself, and no person has yet.
  const unsure = (i: Item) => i.side === "book" && why.get(i.id)?.state === "pending" && why.get(i.id)?.queue !== "proposal";
  const unsureCount = all.filter((i) => i.needs_work && unsure(i)).length;
  // Bills that only sit in another month settle themselves, so they are listed under their own filter and not as work.
  const items = all.filter((i) => (judge ? i.needs_work && unsure(i) : mine ? i.assignee === me.id : status || i.needs_work));
  const back = `/months/${id}${mine ? "?mine=1" : status ? `?status=${status}` : ""}`;
  const canRun = can(me.role, "executive", "approver");
  const ticks = canRun && status !== "reconciled" && status !== "settled";

  return (
    <main className="page">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1 basis-96">
          <PageHead icon={TriangleAlert}>Exceptions</PageHead>
          <p className="lede">
            Bills where your books and the portal (GSTR-2B) disagree. Fix the ones that are wrong, and settle the rest: carry a late bill to next month, accept the lower amount, or say you will not claim it. Each bill shows the likely reason it differs, which you can accept, change or reject. Close matches wait in Review pairs.
          </p>
        </div>
      </div>
      {err && <p role="alert" className="mt-4 text-sm font-medium text-bad">{err}</p>}
      <div className="mt-5 border-t pt-5">
        <StackBar segs={[
          { label: "Reconciled", n: summary.reconciled ?? 0, cls: "bg-good" },
          { label: "Mismatched", n: summary.mismatched ?? 0, cls: "bg-bad" },
          { label: "Only in books", n: summary.only_in_books ?? 0, cls: "bg-warn" },
          { label: "Only on portal", n: summary.only_on_portal ?? 0, cls: "bg-brand" },
          { label: "In another month", n: summary.mismatch_in_period ?? 0, cls: "bg-foreground/40" },
          ...(summary.settled ? [{ label: "Settled", n: summary.settled, cls: "bg-good/50" }] : []),
        ]} />
      </div>
      <nav className="mt-5 flex flex-wrap items-center gap-2" aria-label="Filter by status">
        <Link href={`/months/${id}`} className={buttonVariants({ variant: !status && !mine && !judge ? "secondary" : "outline", size: "sm" })} aria-current={!status && !mine && !judge ? "true" : undefined}>
          All open <span className="ml-1 tabular-nums text-muted-foreground">{open}</span>
        </Link>
        {Object.keys(LABEL).filter((s) => s !== "reconciled").map((s) => (
          <Link key={s} href={`/months/${id}?status=${s}`} className={buttonVariants({ variant: status === s ? "secondary" : "outline", size: "sm" })} aria-current={status === s ? "true" : undefined}>
            {LABEL[s]} <span className="ml-1 tabular-nums text-muted-foreground">{summary[s] ?? 0}</span>
          </Link>
        ))}
        <Link href={`/months/${id}?status=reconciled`} className={buttonVariants({ variant: status === "reconciled" ? "secondary" : "ghost", size: "sm" })} aria-current={status === "reconciled" ? "true" : undefined}>
          Reconciled <span className="ml-1 tabular-nums text-good">{summary.reconciled ?? 0}</span>
        </Link>
        <Link href={`/months/${id}?status=settled`} className={buttonVariants({ variant: status === "settled" ? "secondary" : "ghost", size: "sm" })} aria-current={status === "settled" ? "true" : undefined}>
          Settled <span className="ml-1 tabular-nums text-good">{summary.settled ?? 0}</span>
        </Link>
        <Link href={`/months/${id}?judge=1`} className={buttonVariants({ variant: judge ? "secondary" : "outline", size: "sm" })} aria-current={judge ? "true" : undefined}>
          Needs your judgement <span className="ml-1 tabular-nums text-warn">{unsureCount}</span>
        </Link>
        {team.length > 1 && <Link href={`/months/${id}?mine=1`} className={buttonVariants({ variant: mine ? "secondary" : "ghost", size: "sm" })} aria-current={mine ? "true" : undefined}>Given to me</Link>}
        {canRun && (
          <form action={runMatching} className="ml-auto">
            <input type="hidden" name="id" value={id} />
            <Button variant="outline" size="sm">Re-run matching</Button>
          </form>
        )}
        {canRun && (
          <form action={runExplain}>
            <input type="hidden" name="id" value={id} />
            <Button variant="outline" size="sm" title="Uses your model settings for wording and second opinions, when a model is set up">Explain again</Button>
          </form>
        )}
      </nav>
      {ticks && items.length > 0 && <SettleBar key={status ?? "all"} status={status} back={back} />}
      {items.length > 0 && (
      <Table className={status === "reconciled" ? "min-w-[46rem]" : "min-w-[60rem]"}>
        <TableHeader>
          <TableRow>{ticks && <TableHead className="w-8"><span className="sr-only">Tick</span></TableHead>}<TableHead className="w-28">Status</TableHead><TableHead>Supplier</TableHead><TableHead>Invoice no (raw)</TableHead>
            <TableHead className="w-28 text-right">Taxable (₹)</TableHead><TableHead className="w-24 text-right">Tax (₹)</TableHead>{status !== "reconciled" && <><TableHead className="w-60">What differs</TableHead><TableHead className="w-40">Next step</TableHead></>}</TableRow>
        </TableHeader>
        <TableBody>
          {items.map((i) => (
            <TableRow key={`${i.side}-${i.id}`}>
              {ticks && <TableCell>{!i.settled && <input type="checkbox" form="settle" name="bill" value={`${i.side}:${i.id}`} aria-label={`Tick ${i.supplier_name}, bill ${i.invoice_no}`} className="size-4" />}</TableCell>}
              <TableCell><Chip>{LABEL[i.status] ?? i.status}</Chip>{i.doc_type === "credit_note" && <div className="text-xs font-medium text-warn">Credit note</div>}<div className="mt-1 text-xs text-muted-foreground">{i.side === "book" ? "In books" : "On portal"}</div></TableCell>
              <TableCell className="whitespace-normal">{i.supplier_name}<div className="font-mono text-xs text-muted-foreground">{i.gstin}</div>{i.vendor_note && <div className="mt-1 text-xs text-warn">Policy: {i.vendor_note}</div>}</TableCell>
              <TableCell><span className="font-mono">{JSON.stringify(i.invoice_no).slice(1, -1)}</span><div className="text-xs text-muted-foreground">{i.invoice_date}</div></TableCell>
              <TableCell className="text-right">{inr(i.taxable)}</TableCell>
              <TableCell className="text-right">{inr(i.tax)}</TableCell>
              {status !== "reconciled" && (
                <>
                  <TableCell className="text-xs">
                    {i.duplicate && <div className="font-medium text-warn">Duplicate, not paired</div>}
                    {deltaLines(i.features?.deltas as Record<string, unknown>).map((l) => <div key={l} className={cn("text-bad")}>{l}</div>)}
                    {i.status === "mismatch_in_period" ? <div>{i.partner_period ? `On the portal in ${periodLabel(i.partner_period)}. The credit is claimed in the later month.` : ""}</div>
                      : !i.duplicate && !Object.keys((i.features?.deltas as object) ?? {}).length && <span className="text-muted-foreground">No matching record on the other side</span>}
                    {i.side === "book" && !i.settled && why.has(i.id) && <Reason w={why.get(i.id)!} month={id} invoice={i.invoice_no} causes={causes} canAct={canRun} />}
                  </TableCell>
                  <TableCell className="text-xs">{i.settled ? <Settled i={i} back={back} canEdit={canRun} /> : <NextStep i={i} month={id} canEdit={canRun} cause={i.side === "book" ? why.get(i.id)?.final_cause ?? (why.get(i.id)?.state === "pending" ? why.get(i.id)?.cause : undefined) : undefined} />}<Talk i={i} team={team} back={back} canTalk={me.role !== "auditor"} /></TableCell>
                </>
              )}
            </TableRow>
          ))}
        </TableBody>
      </Table>
      )}
      {items.length === 0 && (
        <p className="mt-8 text-center text-muted-foreground">{status || mine || judge ? "Nothing here." : "Nothing is open. Every bill matches or is settled."}</p>
      )}
      {old.items.length > 0 && (
        <section className="mt-10 border-t pt-6" aria-labelledby="old">
          <h2 id="old" className="!mt-0">Still open from earlier months ({old.items.length})</h2>
          <p className="muted text-sm">{Number(old.tax) > 0 && `${rupee(old.tax)} of credit is waiting. `}A bill leaves this list by itself when the supplier reports it.</p>
          <ul className="mt-2 border-t">{old.items.slice(0, 100).map((o) => (
            <li key={`${o.side}-${o.id}`} className="flex flex-wrap items-baseline justify-between gap-x-6 border-b py-2 text-sm">
              <span>{o.supplier_name}, bill <span className="font-mono">{o.invoice_no}</span>{o.note && <span className="text-muted-foreground"> ({o.note})</span>}</span>
              <span className="tabular-nums">{rupee(o.waiting)} · {LABEL[o.status]} · <Link href={`/months/${o.month_id}`}>{periodLabel(o.period)}</Link></span>
            </li>))}</ul>
          {old.items.length > 100 && <p className="mt-2 text-sm text-muted-foreground">And {old.items.length - 100} more. The Excel download has them all.</p>}
        </section>
      )}
    </main>
  );
}

const FIXABLE: [keyof Item, string, string][] = [
  ["gstin", "supplier_gstin", "Supplier GSTIN"], ["invoice_no", "invoice_no", "Invoice number"], ["taxable", "taxable", "Taxable"],
  ["igst", "igst", "IGST"], ["cgst", "cgst", "CGST"], ["sgst", "sgst", "SGST"],
];

function Settled({ i, back, canEdit }: { i: Item; back: string; canEdit: boolean }) {
  return (
    <div className="grid gap-2">
      <p className="[overflow-wrap:anywhere]"><span className="font-medium text-good">{DONE[i.resolution ?? ""] ?? "Rejected in IMS"}</span>{i.resolved_by && ` by ${i.resolved_by}`}{i.note && `: ${i.note}`}</p>
      {canEdit && i.resolution && <form action={settleBills}><input type="hidden" name="bill" value={`${i.side}:${i.id}`} /><input type="hidden" name="resolution" value="reopen" /><input type="hidden" name="back" value={back} /><Button variant="outline" size="sm">Open again</Button></form>}
    </div>
  );
}

// Who has it, by when, and what was said.
function Talk({ i, team, back, canTalk }: { i: Item; team: Person[]; back: string; canTalk: boolean }) {
  const late = i.due_on && i.due_on < new Date().toISOString().slice(0, 10);
  return (
    <div className="mt-2 grid gap-1">
      {i.supplier_says && <p className="[overflow-wrap:anywhere]">Supplier says: {SAYS[i.supplier_says.answer]}{i.supplier_says.filed_on && ` ${i.supplier_says.filed_on.split("-").reverse().join("-")}`}{i.supplier_says.as_filed && `, as ${i.supplier_says.as_filed}`}{i.supplier_says.note && `. "${i.supplier_says.note}"`}</p>}
      {i.assignee_email && <p className="[overflow-wrap:anywhere]">With {i.assignee_email}{i.due_on && <span className={late ? "font-medium text-bad" : ""}>, by {i.due_on.split("-").reverse().join("-")}</span>}</p>}
      {canTalk && <Popup id={`talk-${i.side}-${i.id}`} label={i.comments.length ? `Comments (${i.comments.length})` : team.length > 1 ? "Give to someone" : "Comment"} title={`${i.supplier_name}, bill ${i.invoice_no}`}>
        {i.comments.length > 0 && <ul className="mb-3 grid gap-2">{i.comments.map((c, n) => <li key={n} className="border-l-2 pl-2"><p className="whitespace-pre-wrap">{c.body}</p><p className="text-xs text-muted-foreground">{c.by}, {c.at.slice(0, 10)}</p></li>)}</ul>}
        <form action={assignBill} className="grid gap-3">
          <input type="hidden" name="bill" value={`${i.side}:${i.id}`} /><input type="hidden" name="back" value={back} />
          <label className="grid gap-1">Who should handle it<NativeSelect name="assignee" defaultValue={i.assignee ?? ""}><option value="">Nobody</option>{team.map((p) => <option key={p.user_id} value={p.user_id}>{p.email}</option>)}</NativeSelect></label>
          <label className="grid gap-1">By when<Input type="date" name="due_on" defaultValue={i.due_on ?? ""} /></label>
          <label className="grid gap-1">Comment<Textarea name="comment" rows={3} maxLength={2000} /></label>
          <Button size="sm">Save</Button>
          <p className="text-xs text-muted-foreground">They see it on their home page. Nothing is emailed.</p>
        </form>
      </Popup>}
    </div>
  );
}

// Why the bill differs, beside what differs. A person accepts, changes or rejects it.
function Reason({ w, month, invoice, causes, canAct }: { w: Why; month: string; invoice: string; causes: { cause: string }[]; canAct: boolean }) {
  const hidden = <><input type="hidden" name="explanation" value={w.id} /><input type="hidden" name="id" value={month} /></>;
  return (
    <div className="mt-2 grid gap-1 border-t pt-2 whitespace-normal [overflow-wrap:anywhere]">
      {w.state === "rejected" ? <p className="text-muted-foreground">Suggested reason rejected by {w.reviewed_by}.</p>
        : <p className="font-medium">{w.state === "pending" && w.cause !== "UNKNOWN" ? "Likely: " : ""}{w.narration?.reason ?? w.label}</p>}
      {w.state === "edited" && <p>{w.final_action}</p>}
      {w.narration && <p className="text-muted-foreground">{w.narration.next_action} (Written by {w.narration.model_version})</p>}
      {w.state === "pending" && w.queue !== "proposal" && w.cause !== "UNKNOWN" && <p className="text-warn">Not sure. {w.queue_reason}</p>}
      {w.opinion && <p className="text-muted-foreground">Second opinion: {w.opinion.reason ?? w.opinion.why}</p>}
      <details><summary className="cursor-pointer text-muted-foreground">Evidence</summary>{w.evidence.map((e) => <div key={e}>{w.supplied[e]}</div>)}</details>
      {w.state !== "pending" ? w.state !== "rejected" && <p className="text-muted-foreground">Checked by {w.reviewed_by}</p> : canAct && (
        <div className="flex flex-wrap gap-1">
          {(["accept", "reject"] as const).map((d) => <form key={d} action={decideExplanation}>{hidden}<input type="hidden" name="decision" value={d} /><Button variant="outline" size="sm" className="capitalize">{d}</Button></form>)}
          <Popup id={`why-${w.id}`} label="Change" title={`Change the reason for ${invoice}`}>
            <form action={decideExplanation} className="grid gap-3">
              {hidden}<input type="hidden" name="decision" value="edit" />
              <NativeSelect name="cause" defaultValue={w.cause}>{causes.map((c) => <option key={c.cause} value={c.cause}>{c.cause.toLowerCase().replace(/_/g, " ")}</option>)}</NativeSelect>
              <Input name="action" placeholder="Next step (optional)" />
              <Button size="sm">Save change</Button>
            </form>
          </Popup>
        </div>
      )}
    </div>
  );
}

// One line of advice per row, plus the actions that can be taken from here.
function NextStep({ i, month, canEdit, cause }: { i: Item; month: string; canEdit: boolean; cause?: string }) {
  const inBooks = i.side === "book";
  // The step that fits the likely reason is drawn as the main button.
  const askable = inBooks && i.status === "only_in_books" && !i.duplicate && i.doc_type !== "credit_note" && !!i.gstin && i.gstin !== "UNREGISTERED";
  const pairs = askable && cause === "INV_NUMBER_FORMAT";  // a pair to confirm, not an entry to correct
  const main = i.duplicate ? "remove" : pairs ? "pair" : askable && (!cause || cause.startsWith("SUP_")) ? "ask" : cause && /^(BUY_|INV_(WRONG_GSTIN|VALUE))/.test(cause) ? "fix" : "";
  const advice = i.doc_type === "credit_note" && inBooks && !i.duplicate ? "Already taken off your claim, whether or not the supplier has reported it. Check the amount, then settle it."
    : i.duplicate
    ? inBooks ? "Entered twice. Remove the extra one." : "The portal lists this twice. Reject the extra one."
    : i.status === "only_on_portal" ? "If you have this bill, add it. If it is not yours, reject it."
    : pairs ? "The portal has what looks like this bill under another number. Compare the two, then confirm the pair."
    : i.status === "only_in_books" ? "Check our entry. If it is right, ask the supplier to file it and carry it to next month."
    : inBooks ? "Compare with the bill. Correct our entry, ask the supplier to amend theirs, or accept the lower amount." : "If their figure is wrong, keep it pending or reject it.";
  return (
    <div className="grid gap-2">
      {!inBooks && <p className="flex flex-wrap gap-3">
        {i.status === "only_on_portal" && !i.duplicate && <Link href="/intake">Add the bill</Link>}
        <Link href={`/months/${month}/ims`}>Decide in IMS</Link>
      </p>}
      {pairs && <Link href={`/months/${month}/review`} className={buttonVariants({ size: "sm" })}>Review the pair</Link>}
      {askable && !pairs && <Link href={`/months/${month}/chase`} className={main === "ask" ? buttonVariants({ size: "sm" }) : undefined}>Ask the supplier</Link>}
      {inBooks && canEdit && (
        <>
          <Popup id={`fix-${i.id}`} variant={main === "fix" ? "default" : "outline"} label="Correct entry" title={`Correct ${i.invoice_no} in our books`}>
            <form action={fixBook} className="grid gap-3">
              <input type="hidden" name="id" value={month} /><input type="hidden" name="book" value={i.id} />
              {FIXABLE.map(([key, name, label]) => (
                <label key={name} className="grid gap-1">{label}<Input name={name} defaultValue={String(i[key] ?? "")} /></label>
              ))}
              <label className="grid gap-1">Kind<NativeSelect name="doc_type" defaultValue={i.doc_type}><option value="invoice">Bill</option><option value="credit_note">Credit note or return (lowers the claim)</option><option value="debit_note">Extra charge from the supplier</option></NativeSelect></label>
              <Button size="sm">Save and re-match</Button>
            </form>
          </Popup>
          <Popup id={`remove-${i.id}`} variant={main === "remove" ? "default" : "outline"} label="Remove entry" title={`Remove ${i.invoice_no}?`}>
            <p className="mb-3 text-muted-foreground">It leaves your books and matching runs again. The old values stay in the audit log.</p>
            <form action={removeBook}>
              <input type="hidden" name="id" value={month} /><input type="hidden" name="book" value={i.id} />
              <Button size="sm">Yes, remove it</Button>
            </form>
          </Popup>
        </>
      )}
      <p className="text-muted-foreground">{advice}</p>
    </div>
  );
}
