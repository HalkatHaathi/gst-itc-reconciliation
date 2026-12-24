import { can } from "@/lib/roles";
import Link from "next/link";
import { ArrowRight, Check, CircleCheck, FileQuestion, GitCompare, ListChecks, PackageX, ReceiptText, ShieldCheck, Upload, type LucideIcon } from "lucide-react";
import { api } from "@/lib/api";
import { Chip, human } from "@/components/chip";
import { PeriodBars, Ring, StackBar } from "@/components/viz";
import { Button, buttonVariants } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { cn } from "@/lib/utils";
import { Companies, Invites, MyWork } from "@/components/home-lists";
import { OwnerHome } from "@/components/owner-home";
import { Popup } from "@/components/popup";
import { dueText, periodLabel } from "@/lib/format";
import { runMatching, setStatus } from "./actions";

type Month = { id: number; period: string; status: string; invoice_count: number; books: number; portal: number; needs_other: string[]; settings_changed: string[] };
type Me = { email: string; role: string; tenant: string };

// Read per request: the board must show what is in the database now.
export const dynamic = "force-dynamic";

const json = async <T,>(path: string, fallback: T): Promise<T> => {
  const r = await api(path);
  return r.ok ? r.json() : fallback;
};

export default async function Home({ searchParams }: { searchParams: Promise<{ month?: string }> }) {
  const me: Me = await (await api("/api/me")).json();
  const months: Month[] = await json("/api/months", []);
  const sorted = [...months].sort((a, b) => b.period.localeCompare(a.period));
  // Work on the newest period that is not yet approved; if everything is approved, the newest.
  const current = sorted.find((m) => m.status !== "approved") ?? sorted[0];
  if (me.role === "owner") {
    const { month } = await searchParams;
    return <OwnerHome tenant={me.tenant} months={sorted} current={sorted.find((m) => String(m.id) === month) ?? current} />;
  }
  const canRun = can(me.role, "executive", "approver");

  if (!current) {
    const first = [
      { icon: Upload, label: "Load books", text: "Upload the month's purchase register." },
      { icon: GitCompare, label: "Match", text: "Compare it with the portal statement (GSTR-2B)." },
      { icon: ListChecks, label: "Review", text: "Decide the likely pairs and resolve what differs." },
      { icon: ShieldCheck, label: "Approve", text: "An approver signs the period off." },
    ];
    return (
      <main className="page">
        <div className="grid gap-12 border-b pb-12 pt-6 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)] lg:items-center">
          <div>
            <p className="text-sm text-muted-foreground">{me.tenant}</p>
            <h1 className="mt-1 text-5xl" style={{ lineHeight: 1.05 }}>Start with your first month.</h1>
            <p className="lede mt-4 text-base">Load a purchase register and this page becomes your return: what matches, what differs, and what needs a decision before the filing date.</p>
            <Link href="/intake" className={cn(buttonVariants({ size: "lg" }), "mt-8 h-11 px-5 text-sm")}><Upload />Load purchase books <ArrowRight /></Link>
          </div>
          <div className="flex items-center justify-center gap-8" aria-hidden>
            <Ring value={0} total={0} label="reconciled" size={200} />
          </div>
        </div>
        <Invites />
        <Companies />
        <ol className="grid border-b sm:grid-cols-2 lg:grid-cols-4" aria-label="How it works">
          {first.map((f, i) => (
            <li key={f.label} className="border-b py-6 pr-6 last:border-b-0 sm:odd:border-r sm:[&:nth-child(n+3)]:border-b-0 lg:border-b-0 lg:border-r lg:pl-6 lg:first:pl-0 lg:last:border-r-0">
              <div className="flex items-center gap-2 text-sm font-medium"><f.icon className="size-4 text-brand" aria-hidden />{f.label}<span className="sr-only"> (step {i + 1})</span></div>
              <p className="mt-2 text-sm text-muted-foreground">{f.text}</p>
            </li>
          ))}
        </ol>
      </main>
    );
  }

  const ex = await json<{ summary: Record<string, number>; open: number }>(`/api/months/${current.id}/exceptions`, { summary: {}, open: 0 });
  const rq = await json<{ counts: Record<string, number> }>(`/api/months/${current.id}/review-queue`, { counts: {} });
  const s = ex.summary;
  // With no GSTR-2B every bill looks unmatched, so nothing has really been compared yet.
  const matched = current.portal > 0 && Object.values(s).some((n) => n > 0);
  const pending = rq.counts.pending ?? 0;
  const open = ex.open;
  const approved = current.status === "approved";
  const base = `/months/${current.id}`;

  const steps = [
    { label: "Load books", done: current.books > 0, href: "/intake" },
    { label: "Load GSTR-2B", done: current.portal > 0, href: `/intake?period=${current.period}` },
    { label: "Match", done: matched },
    { label: "Review pairs", done: matched && pending === 0, href: `${base}/review` },
    { label: "Resolve exceptions", done: matched && open === 0, href: base },
    { label: "Approve", done: approved },
  ];
  const nextIdx = steps.findIndex((x) => !x.done);

  // One sentence and one button for whatever comes next.
  let headline = "This period is approved.", detail = "Nothing more to do here. Nothing is filed from this tool.";
  let action: React.ReactNode = <Link href={base} className={buttonVariants({ variant: "outline" })}>Open period</Link>;
  if (nextIdx === 0) {
    headline = "Load your purchase books.";
    detail = "Upload the month's purchase register so it can be compared with the portal statement (GSTR-2B).";
    action = <Link href="/intake" className={buttonVariants()}>Load books <ArrowRight /></Link>;
  } else if (nextIdx === 1) {
    headline = "Load the GSTR-2B for this month.";
    detail = "It lists what suppliers reported. Without it there is nothing to compare the books with.";
    action = <Link href={`/intake?period=${current.period}`} className={buttonVariants()}>Load GSTR-2B <ArrowRight /></Link>;
  } else if (nextIdx === 2) {
    headline = "Run matching.";
    detail = `${current.books} invoices in books and ${current.portal} on the portal are ready to be compared.`;
    action = canRun ? (
      <form action={runMatching}><input type="hidden" name="id" value={current.id} /><Button>Run matching</Button></form>
    ) : <span className="text-sm text-muted-foreground">An accounts executive or approver runs matching.</span>;
  } else if (nextIdx === 3) {
    headline = `${pending} proposed pair${pending === 1 ? "" : "s"} need${pending === 1 ? "s" : ""} a decision.`;
    detail = "These are likely matches the exact rules could not make. Nothing is paired until a person confirms it.";
    action = <Link href={`${base}/review`} className={buttonVariants()}>Review pairs <ArrowRight /></Link>;
  } else if (nextIdx === 4) {
    headline = `${open} invoice${open === 1 ? "" : "s"} still differ${open === 1 ? "s" : ""} between books and portal.`;
    detail = "Correct the ones that are wrong and settle the rest: carry a late bill to next month, accept the lower amount, or do not claim it.";
    action = <Link href={base} className={buttonVariants()}>Work exceptions <ArrowRight /></Link>;
  } else if (nextIdx === 5) {
    headline = "Everything is resolved. Ready for approval.";
    detail = can(me.role, "approver") ? "Check the credit at risk, then approve this period." : "An approver signs this period off.";
    action = can(me.role, "approver") ? (
      <Approve month={current} label="Approve period" />
    ) : <Link href={`${base}/leakage`} className={buttonVariants({ variant: "outline" })}>See credit at risk</Link>;
  }

  const due = dueText(current.period);
  const tiles: { label: string; n: number; href: string; tone: string; icon: LucideIcon }[] = [
    { label: "Mismatched", n: s.mismatched ?? 0, href: `${base}?status=mismatched`, tone: "text-bad", icon: ReceiptText },
    { label: "Only in books", n: s.only_in_books ?? 0, href: `${base}?status=only_in_books`, tone: "text-bad", icon: PackageX },
    { label: "Only on portal", n: s.only_on_portal ?? 0, href: `${base}?status=only_on_portal`, tone: "text-warn", icon: FileQuestion },
    { label: "Pairs to review", n: pending, href: `${base}/review`, tone: "text-warn", icon: GitCompare },
    { label: "Reconciled", n: s.reconciled ?? 0, href: base, tone: "text-good", icon: CircleCheck },
  ];
  const total = Object.values(s).reduce((a, n) => a + n, 0);
  const pct = total ? Math.round(((s.reconciled ?? 0) / total) * 100) : 0;

  return (
    <main className="page">
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-2">
        <div>
          <p className="text-sm text-muted-foreground">GSTR-3B return</p>
          <h1 className="text-5xl">{periodLabel(current.period)}</h1>
        </div>
        <p className={cn("text-sm", due.tone === "bad" ? "font-medium text-bad" : due.tone === "warn" ? "font-medium text-warn" : "text-muted-foreground")}>{due.text}</p>
      </div>

      <section className="mt-8 grid gap-8 border-t pt-6 md:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)]" aria-label="Reconciliation progress">
        <div className="flex items-center gap-6">
          <Ring value={s.reconciled ?? 0} total={matched ? total : 0} label="reconciled" size={168} />
          <div>
            <p className="text-sm text-muted-foreground">Invoices reconciled</p>
            <p className="mt-1 text-sm">{matched ? `${s.reconciled ?? 0} of ${total} invoices agree between books and portal.` : "Run matching to see how many agree."}</p>
          </div>
        </div>
        <div className="self-end">
          <StackBar segs={[
            { label: "Reconciled", n: s.reconciled ?? 0, cls: "bg-good" },
            { label: "Mismatched", n: s.mismatched ?? 0, cls: "bg-bad" },
            { label: "Only in books", n: s.only_in_books ?? 0, cls: "bg-warn" },
            { label: "Only on portal", n: s.only_on_portal ?? 0, cls: "bg-brand" },
            { label: "In another month", n: s.mismatch_in_period ?? 0, cls: "bg-foreground/40" },
            ...(s.settled ? [{ label: "Settled", n: s.settled, cls: "bg-good/50" }] : []),
          ]} />
        </div>
      </section>

      <ol className="mt-8 grid grid-cols-2 border-t sm:grid-cols-3 lg:grid-cols-6" aria-label="Progress">
        {steps.map((st, i) => {
          const state = st.done ? "done" : i === nextIdx ? "next" : "todo";
          const inner = (
            <>
              <span className={cn("grid size-5 shrink-0 place-items-center rounded-full border text-xs font-medium",
                state === "done" && "border-good bg-good text-background", state === "next" && "border-brand bg-brand text-background", state === "todo" && "text-muted-foreground")}>
                {state === "done" ? <Check className="size-3" aria-hidden /> : i + 1}
              </span>
              <span className={cn("text-sm", state === "todo" ? "text-muted-foreground" : "font-medium")}>
                {st.label}<span className="sr-only">{state === "done" ? " (done)" : state === "next" ? " (next)" : " (not yet)"}</span>
              </span>
            </>
          );
          const cls = cn("flex items-center gap-2 border-b py-3 pr-3", state === "next" && "border-b-2 border-b-brand");
          return <li key={st.label}>{st.href && state !== "todo" ? <Link href={st.href} className={cn(cls, "text-foreground no-underline hover:bg-muted hover:no-underline")} aria-current={state === "next" ? "step" : undefined}>{inner}</Link> : <div className={cls} aria-current={state === "next" ? "step" : undefined}>{inner}</div>}</li>;
        })}
      </ol>

      <section className="flex flex-wrap items-center justify-between gap-4 py-6" aria-label="Next step">
        <div className="max-w-[62ch]">
          <p className="text-sm text-muted-foreground">{approved ? "Done" : "Next step"}</p>
          <p className="mt-0.5 text-xl font-semibold" style={{ letterSpacing: "-0.015em" }}>{headline}</p>
          <p className="mt-1 text-sm text-muted-foreground">{detail}</p>
        </div>
        {action}
      </section>
      <Invites />
      <MyWork />

      <div className="grid grid-cols-2 border-t md:grid-cols-5">
        {tiles.map((t) => (
          <Link key={t.label} href={t.href} className="border-b py-4 pr-4 text-foreground no-underline transition-colors hover:bg-muted hover:no-underline md:border-r md:pl-4 md:first:pl-0 md:last:border-r-0">
            <div className="flex items-center gap-1.5 text-sm text-muted-foreground"><t.icon className="size-4" aria-hidden />{t.label}</div>
            <div className={cn("mt-2 text-4xl font-light tabular-nums", t.n > 0 || t.label === "Reconciled" ? t.tone : "text-muted-foreground")} style={{ letterSpacing: "-0.03em" }}>{t.n}</div>
          </Link>
        ))}
      </div>

      {sorted.length > 1 && (
        <section className="mt-8 border-t pt-6" aria-label="Books against portal by period">
          <h2 className="!mt-0 mb-4">Books against portal</h2>
          <PeriodBars rows={sorted.slice(0, 6).map((m) => ({ label: periodLabel(m.period), books: m.books, portal: m.portal }))} />
        </section>
      )}

      <Companies />
      <h2 className="!mt-8">All return periods</h2>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Period</TableHead><TableHead>Status</TableHead>
            <TableHead className="text-right">In books</TableHead><TableHead className="text-right">On portal (2B)</TableHead>
            <TableHead className="text-right">Difference</TableHead><TableHead><span className="sr-only">Actions</span></TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {sorted.map((m) => {
            const diff = m.books - m.portal;
            return (
              <TableRow key={m.id}>
                <TableCell className="font-medium"><Link href={`/months/${m.id}`}>{periodLabel(m.period)}</Link></TableCell>
                <TableCell><Chip>{human(m.status)}</Chip></TableCell>
                <TableCell className="text-right tabular-nums">{m.books}</TableCell>
                <TableCell className="text-right tabular-nums">{m.portal}</TableCell>
                <TableCell className={cn("text-right tabular-nums", diff !== 0 && "font-medium text-bad")}>{diff > 0 ? `+${diff}` : diff}</TableCell>
                <TableCell>
                  <div className="flex flex-wrap justify-end gap-2">
                    <Link href={`/months/${m.id}`} className={buttonVariants({ variant: "outline", size: "sm" })}>Open</Link>
                    {can(me.role, "approver") && m.status !== "in_review" && m.status !== "approved" && (
                      <form action={setStatus}><input type="hidden" name="id" value={m.id} /><input type="hidden" name="status" value="in_review" /><Button size="sm" variant="outline">Mark in review</Button></form>
                    )}
                    {can(me.role, "approver") && m.status !== "approved" && (
                      <Approve month={m} label="Approve" size="sm" />
                    )}
                    {can(me.role, "approver") && m.status === "approved" && (
                      <form action={setStatus}><input type="hidden" name="id" value={m.id} /><input type="hidden" name="status" value="open" /><Button size="sm" variant="outline">Reopen</Button></form>
                    )}
                  </div>
                </TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
    </main>
  );
}

const PROBLEM: Record<string, string> = {
  mismatched: "mismatched", only_in_books: "only in books", only_on_portal: "only on portal", mismatch_in_period: "in another month with a different amount",
};

// Approving with work still open takes a second, informed click.
async function Approve({ month, label, size }: { month: Month; label: string; size?: "sm" }) {
  if (month.needs_other.length) return (
    <Popup id={`approve-${size ?? "main"}-${month.id}`} label={`${label}…`} title="A second person must approve" size={size ?? "default"}>
      <p>You loaded or changed this month&apos;s data, so someone else signs it off: {month.needs_other.join(" or ")}.</p>
    </Popup>
  );
  const { summary, open_by: left } = await json<{ summary: Record<string, number>; open_by: Record<string, number> }>(`/api/months/${month.id}/exceptions`, { summary: {}, open_by: {} });
  const { counts } = await json<{ counts: Record<string, number> }>(`/api/months/${month.id}/review-queue`, { counts: {} });
  const found = Object.entries(PROBLEM).filter(([k]) => left[k]).map(([k, name]) => `${left[k]} ${name}`);
  if (counts.pending) found.push(`${counts.pending} pairs to review`);
  if (!month.portal) found.push("no GSTR-2B is loaded");
  found.push(...month.settings_changed.map((s) => `changed since the last sign-off: ${s}`));
  if (month.books > 0 && !Object.values(summary).some((n) => n > 0)) found.push("matching has not been run");
  const form = (text: string) => (
    <form action={setStatus}>
      <input type="hidden" name="id" value={month.id} /><input type="hidden" name="status" value="approved" />
      <input type="hidden" name="confirm_open" value={found.length ? "1" : ""} />
      <Button size={size}>{text}</Button>
    </form>
  );
  if (!found.length) return form(label);
  return (
    <Popup id={`approve-${size ?? "main"}-${month.id}`} label={`${label}…`} title={`${periodLabel(month.period)} still has open problems`} variant="default" size={size ?? "default"}>
      <ul className="list-disc pl-4 text-bad">{found.map((f) => <li key={f}>{f}</li>)}</ul>
      <p className="my-3 text-muted-foreground">Settle them first to close the month cleanly. If you approve now, they stay on next month&apos;s list. Approving locks your books until the month is reopened.</p>
      {form("Approve anyway")}
    </Popup>
  );
}
