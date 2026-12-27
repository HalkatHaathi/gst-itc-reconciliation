import Link from "next/link";
import { ArrowRight, Check, Upload } from "lucide-react";
import { api } from "@/lib/api";
import { dueText, periodLabel, rupee } from "@/lib/format";
import { cn } from "@/lib/utils";
import { buildChase, runMatching, saveAnswers, saveBusiness, setStatus } from "@/app/actions";
import { Companies, Invites, MyWork } from "@/components/home-lists";
import { Popup } from "@/components/popup";
import { Button, buttonVariants } from "@/components/ui/button";
import { NativeSelect } from "@/components/ui/native-select";

export type Month = { id: number; period: string; status: string; books: number; portal: number; needs_other: string[]; settings_changed: string[] };
type Bill = { book_id: number; invoice_no: string; supplier_name: string; invoice_date: string; amount: string; claim_by: string | null; kind?: string };
type Bucket = { amount: string; count: number; items: Bill[] };
type Question = { supplier_key: string; supplier_name: string; amount: string; bills: number; what: string; guess: string | null; question: string | null };
type View = {
  bills: number; has_2b: boolean; compared: boolean; approved: boolean; waiting: number; in_books: string; safe: string | null; safe_by_tax: Record<string, string> | null;
  credit_notes: { count: number; amount: string }; from_earlier_months: string; sells_exempt: boolean | null; buckets: Record<string, Bucket>; claim: Bucket;
  not_in_books: { amount: string; count: number; items: { supplier_name: string; invoice_no: string; invoice_date: string; amount: string }[] };
  questions: Question[]; rules: { key: string; state: string; reason: string }[];
};

const KIND: [string, string][] = [
  ["business", "Stock or expenses for the business"], ["FOOD_BEVERAGE", "Food or drinks for me or my staff"], ["MOTOR_VEHICLE", "A car: buying, hiring, insuring or repairing it"],
  ["CLUB_MEMBERSHIP", "Club or gym membership"], ["CONSTRUCTION", "Building or renovating my own property"], ["PERSONAL", "For home or personal use"], ["ask_ca", "Not sure, or a mix: ask a CA"],
];
// Every place a rupee of tax can be when it is not in the safe figure.
export const OUTSIDE: [string, string][] = [["missing", "Supplier has not reported it"], ["confirm_pair", "Looks like a match, needs your yes"], ["differs", "Amount or tax type differs"], ["answer", "Waiting for your answer"], ["ask_ca", "Ask a CA"],
  ["blocked", "Not allowed: food, cars, personal and similar"], ["other_month", "Reported in a later month: claim it then"], ["not_available", "The portal says this credit is not available"], ["too_late", "Past the last date to claim"], ["twice", "Entered twice"],
  ["carried", "Carried to next month"], ["given_up", "You chose not to claim"], ["rounding", "Small rounding differences"]];
const CA: Record<string, string> = { rcm: "an import, or a purchase where you pay the tax yourself", unsure: "you said you are not sure", mixed: "you also sell things with no GST, so part of this must be given back", deadline: "the last date to claim could not be worked out" };
const day = (d: string) => d.split("-").reverse().join("-");
const n = (c: number, one: string, many = `${one}s`) => `${c} ${c === 1 ? one : many}`;

function Bills({ id, title, items, note }: { id: string; title: string; items: (Omit<Bill, "book_id" | "claim_by"> & { claim_by?: string | null })[]; note?: (b: { kind?: string; claim_by?: string | null }) => string }) {
  return (
    <Popup id={id} label="See bills" title={title}>
      <ul className="divide-y">{items.map((b, i) => (
        <li key={i} className="py-2"><div className="flex justify-between gap-3"><span className="font-medium">{b.supplier_name}</span><span className="tabular-nums">{rupee(b.amount)}</span></div>
          <div className="text-xs text-muted-foreground">Bill {b.invoice_no}, {day(b.invoice_date)}{note?.(b) ? `. ${note(b)}` : ""}</div></li>))}</ul>
      {items.length === 200 && <p className="mt-2 text-xs text-muted-foreground">Showing the 200 largest.</p>}
    </Popup>
  );
}

function Task({ title, text, children }: { title: string; text: string; children: React.ReactNode }) {
  return (
    <li className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 border-b py-4">
      <div className="min-w-0 max-w-[62ch] flex-1 basis-72"><p className="font-medium">{title}</p><p className="mt-0.5 text-sm text-muted-foreground">{text}</p></div>
      <div className="flex flex-wrap gap-2">{children}</div>
    </li>
  );
}

export async function OwnerHome({ tenant, months, current }: { tenant: string; months: Month[]; current?: Month }) {
  if (!current) {
    return (
      <main className="page page-narrow">
        <p className="text-sm text-muted-foreground">{tenant}</p>
        <h1 className="mt-1">See how much GST you can safely claim back</h1>
        <ol className="mt-6 border-t">{["Upload your purchase bills for the month.", "Upload your GSTR-2B from the GST portal.", "Answer a few plain questions, once per supplier.", "See one figure in rupees, and what to do about the rest."].map((t, i) => (
          <li key={t} className="flex gap-3 border-b py-3"><span className="text-muted-foreground tabular-nums">{i + 1}</span>{t}</li>))}</ol>
        <Link href="/intake" className={cn(buttonVariants(), "mt-6")}><Upload />Start with your bills</Link>
        <Companies />
      </main>
    );
  }
  const res = await api(`/api/months/${current.id}/owner`);
  if (!res.ok) {
    const why = (await res.json().catch(() => ({}))).detail;
    return <main className="page page-narrow"><h1>{periodLabel(current.period)}</h1><p className="lede">{typeof why === "string" ? why : "This month could not be shown. Try again."}</p></main>;
  }
  const v: View = await res.json();
  const b = v.buckets, base = `/months/${current.id}`, up = `/intake?period=${current.period}`, due = dueText(current.period);
  const settled = v.has_2b && v.compared && v.bills > 0;
  const tasks: React.ReactNode[] = [];
  if (!v.bills) tasks.push(<Task key="bills" title="Upload your purchase bills" text={`Nothing is loaded for ${periodLabel(current.period)} yet.`}><Link href={up} className={buttonVariants()}>Upload bills</Link></Task>);
  if (!v.has_2b) tasks.push(<Task key="2b" title="Upload your GSTR-2B" text="It shows what your suppliers reported to the government. Until it is here, nobody can say what is safe to claim."><Link href={up} className={buttonVariants()}>Upload GSTR-2B</Link></Task>);
  if (v.has_2b && !v.compared && v.bills > 0) tasks.push(<Task key="run" title="Compare your bills with the GSTR-2B" text="Some bills have not been compared yet."><form action={runMatching}><input type="hidden" name="id" value={current.id} /><Button>Compare now</Button></form></Task>);
  if (v.waiting) tasks.push(<Task key="wait" title={`Check ${n(v.waiting, "bill")} we could not read for certain`} text="They are not counted until you confirm them."><Link href={`${up}#waiting`} className={buttonVariants({ variant: "outline" })}>Check them</Link></Task>);
  if (settled) {
    if (v.sells_exempt === null) tasks.push(
      <Task key="exempt" title="Do you sell anything that has no GST on it?" text="For example fresh vegetables, loose milk or school fees. If you do, part of the GST on your purchases must be given back.">
        <form action={saveBusiness} className="flex gap-2"><Button name="sells_exempt" value="no" variant="outline">No</Button><Button name="sells_exempt" value="yes" variant="outline">Yes or not sure</Button></form></Task>);
    if (b.confirm_pair.count) tasks.push(<Task key="pair" title={`Are these the same bills? ${rupee(b.confirm_pair.amount)}`} text={`${n(b.confirm_pair.count, "bill looks", "bills look")} like something your supplier reported with a slightly different number or date.`}><Link href={`${base}/review`} className={buttonVariants({ variant: "outline" })}>Check and confirm</Link></Task>);
    if (b.missing.count) tasks.push(<Task key="miss" title={`Ask suppliers about ${rupee(b.missing.amount)}`} text={`${n(b.missing.count, "bill")} not in your GSTR-2B. First check that you received the goods, then ask the supplier. You can claim once it shows up.`}><Bills id="miss" title="Not reported by the supplier" items={b.missing.items} note={(x) => x.claim_by ? `Last date to claim: ${day(x.claim_by)}` : ""} /><form action={buildChase}><input type="hidden" name="id" value={current.id} /><input type="hidden" name="open" value="1" /><Button variant="outline" size="sm">Write messages</Button></form><Link href={`${base}?status=only_in_books`} className={buttonVariants({ variant: "outline", size: "sm" })}>Carry to next month</Link></Task>);
    if (b.differs.count) tasks.push(<Task key="diff" title={`Fix amounts that differ: ${rupee(b.differs.amount)}`} text="The supplier reported less tax than your bill shows, or a different type of tax. Correct your entry if it is wrong, ask the supplier to correct theirs, or accept the lower amount."><Link href={`${base}?status=mismatched`} className={buttonVariants({ variant: "outline" })}>See and fix</Link></Task>);
    if (b.twice.count) tasks.push(<Task key="twice" title={`Remove bills entered twice: ${rupee(b.twice.amount)}`} text="The same supplier and bill number appear more than once. The extra copy is not counted."><Bills id="twice" title="Entered twice" items={b.twice.items} /><Link href={`${base}?status=only_in_books`} className={buttonVariants({ variant: "outline", size: "sm" })}>Remove</Link></Task>);
    if (v.not_in_books.count) tasks.push(<Task key="extra" title={`Find missing bills worth ${rupee(v.not_in_books.amount)}`} text={`Suppliers reported ${n(v.not_in_books.count, "bill")} that you have not entered. Add the ones that are yours. If you do not know the supplier, do not claim it.`}><Bills id="extra" title="Reported by suppliers, not in your bills" items={v.not_in_books.items} /><Link href={up} className={buttonVariants({ variant: "outline", size: "sm" })}>Add bills</Link></Task>);
    if (b.ask_ca.count) tasks.push(<Task key="ca" title={`Ask a CA about ${rupee(b.ask_ca.amount)}`} text="This depends on judgement, so it is kept out of the safe figure."><Bills id="ca" title="Ask a CA" items={b.ask_ca.items} note={(x) => `Why: ${CA[x.kind ?? ""] ?? "needs an expert"}`} /></Task>);
  }
  const rest = OUTSIDE;
  const open = [...(b.answer.count ? [`${rupee(b.answer.amount)} is waiting for your answers`] : []), ...(b.confirm_pair.count ? [`${n(b.confirm_pair.count, "likely match", "likely matches")} not confirmed`] : []),
    ...(b.missing.count ? [`${n(b.missing.count, "bill")} not reported by suppliers`] : []), ...(b.differs.count ? [`${n(b.differs.count, "bill")} with a different amount`] : []), ...(b.twice.count ? [`${n(b.twice.count, "bill")} entered twice`] : []),
    ...(v.not_in_books.count ? [`${n(v.not_in_books.count, "supplier bill")} not in your books`] : []), ...(v.waiting ? [`${n(v.waiting, "bill")} waiting for a check`] : []),
    ...(current?.settings_changed ?? []).map((s) => `Changed since the last sign-off: ${s}`)];

  return (
    <main className="page">
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-2">
        <h1>{periodLabel(current.period)}</h1>
        <p className={cn("text-sm", v.approved ? "text-good" : due.tone === "bad" ? "font-medium text-bad" : due.tone === "warn" ? "font-medium text-warn" : "text-muted-foreground")}>{v.approved ? "Signed off" : due.text}</p>
      </div>

      <section className="mt-6 grid gap-x-12 gap-y-6 border-t pt-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]" aria-label="What you can claim">
        <div>
          <p className="text-sm text-muted-foreground">Safe to claim this month</p>
          <p className={cn("mt-1 text-5xl font-light tabular-nums", settled ? "text-good" : "text-muted-foreground")} style={{ letterSpacing: "-0.03em" }}>{settled ? rupee(v.safe) : "Not known yet"}</p>
          {settled ? <>
            <p className="mt-2 text-sm text-muted-foreground">Out of {rupee(v.in_books)} GST on {n(v.bills, "bill")}.{Number(v.from_earlier_months) > 0 && ` Includes ${rupee(v.from_earlier_months)} from earlier months that suppliers reported late.`}{v.credit_notes.count > 0 && ` ${rupee(v.credit_notes.amount)} was taken off for ${n(v.credit_notes.count, "supplier credit note")}.`}</p>
            <dl className="mt-4 flex flex-wrap gap-x-8 gap-y-2 text-sm">{Object.entries(v.safe_by_tax ?? {}).map(([k, x]) => <div key={k}><dt className="text-muted-foreground">{k.toUpperCase()}</dt><dd className="font-medium tabular-nums">{rupee(x)}</dd></div>)}</dl>
          </> : <p className="mt-2 text-sm text-muted-foreground">{v.bills ? `Your ${n(v.bills, "bill")} carry ${rupee(v.in_books)} GST. How much is safe depends on what your suppliers reported.` : "Upload your bills and GSTR-2B to find out."}</p>}
        </div>
        {settled && <div>
          <p className="text-sm text-muted-foreground">Not in that figure</p>
          <ul className="mt-1">{rest.filter(([k]) => b[k].count).map(([k, label]) => <li key={k} className="flex justify-between gap-4 border-b py-2 text-sm"><span>{label}</span><span className="tabular-nums">{rupee(b[k].amount)}</span></li>)}
            {rest.every(([k]) => !b[k].count) && <li className="flex items-center gap-2 py-2 text-sm"><Check className="size-4 text-good" aria-hidden />Nothing. Every bill is safe.</li>}</ul>
        </div>}
      </section>

      {settled && v.questions.length > 0 && (
        <section className="mt-10 border-t pt-6" aria-labelledby="ask">
          <h2 id="ask" className="!mt-0">What did you buy? {rupee(b.answer.amount)} is waiting on this</h2>
          <p className="muted text-sm">GST on some things, such as food for staff, cannot be claimed. You are asked once per supplier. Our guess is filled in where there is one; change it if it is wrong.</p>
          <form action={saveAnswers} className="mt-3">
            <ul className="border-t">{v.questions.map((q) => (
              <li key={q.supplier_key} className="grid items-center gap-x-6 gap-y-2 border-b py-3 md:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
                <div><p className="font-medium">{q.supplier_name} <span className="font-normal text-muted-foreground tabular-nums">{rupee(q.amount)} on {n(q.bills, "bill")}</span></p>
                  {q.what && <p className="text-xs text-muted-foreground">{q.what}</p>}
                  {q.question && <p className="mt-1 text-sm">{q.question}</p>}</div>
                <NativeSelect name={`s:${q.supplier_key}`} aria-label={`What did you buy from ${q.supplier_name}?`} defaultValue={q.guess ?? ""}>
                  <option value="">Choose…</option>{KIND.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
                </NativeSelect>
              </li>))}</ul>
            <div className="mt-4 flex flex-wrap gap-2"><Button>Save answers</Button>
              {v.questions.some((q) => !q.guess) && <Button variant="outline" name="rest" value="business">Save, and count the unanswered ones as business purchases</Button>}</div>
          </form>
        </section>
      )}

      <Invites />
      <MyWork />
      <section className="mt-10 border-t pt-6" aria-labelledby="todo">
        <h2 id="todo" className="!mt-0">{tasks.length ? "To do" : "Nothing left to do"}</h2>
        <ul className="mt-2 border-t">{tasks}
          {settled && !v.approved && <Task title="Sign off this month" text="Records that you checked it and locks your bills. Nothing is filed: enter the figures above in GSTR-3B, or give them to whoever files for you.">
            {current.needs_other.length ? <p className="max-w-xs text-sm">You loaded or changed this month&apos;s bills, so a second person signs it off: <strong className="font-medium break-words">{current.needs_other.join(" or ")}</strong>.</p> : open.length ? <Popup id="signoff" label="Sign off…" title="Some things are still open" variant="default" size="default"><ul className="list-disc pl-4">{open.map((o) => <li key={o}>{o}</li>)}</ul><p className="my-3 text-muted-foreground">You can sign off now and claim these later, once they are settled.</p><SignOff id={current.id} open /></Popup> : <SignOff id={current.id} />}
          </Task>}
          {settled && <Task title="Give the figures to your CA" text="An Excel file with the GSTR-3B credit figures and every bill behind them."><a href={`${base}/excel`} className={buttonVariants({ variant: "outline" })}>Download for Excel</a></Task>}
          {v.approved && <Task title="This month is signed off" text="Reopen it if you need to change something."><form action={setStatus}><input type="hidden" name="id" value={current.id} /><input type="hidden" name="status" value="open" /><Button variant="outline">Reopen</Button></form></Task>}
        </ul>
      </section>

      <p className="mt-6 max-w-[78ch] text-xs text-muted-foreground">
        {v.rules.every((r) => r.state === "Verified") ? "The tax rules used here were checked by your CA. " : v.rules.some((r) => r.state !== "Standard rule" && r.state !== "Verified") ? "A tax rule this page needs is not settled, so the amounts that depend on it are under Ask a CA. " : "The tax rules used here are standard rules, read from the official law on the government's website. They were not checked by a CA. "}
        <Link href="/rules">See the rules and sources</Link>. <Link href={base}>Open the detailed screens</Link>.
      </p>

      <section className="mt-8 border-t pt-6"><h2 className="!mt-0">For a bank or investor</h2>
        <p className="mt-1 max-w-[78ch] text-sm text-muted-foreground">One page for the last 12 months: credit that is safe, stuck and lost. You download it and send it yourself.</p>
        <a href="/summary.pdf" className={cn(buttonVariants({ variant: "outline" }), "mt-3")}>Download one page (PDF)</a></section>
      <Companies />
      {months.length > 1 && <section className="mt-8 border-t pt-6"><h2 className="!mt-0">Other months</h2>
        <ul className="mt-2 flex flex-wrap gap-2">{months.filter((m) => m.id !== current.id).map((m) => <li key={m.id}><Link href={`/?month=${m.id}`} className={buttonVariants({ variant: "outline", size: "sm" })}>{periodLabel(m.period)}{m.status === "approved" ? ", signed off" : ""} <ArrowRight /></Link></li>)}</ul></section>}
    </main>
  );
}

function SignOff({ id, open }: { id: number; open?: boolean }) {
  return <form action={setStatus}><input type="hidden" name="id" value={id} /><input type="hidden" name="status" value="approved" /><input type="hidden" name="confirm_open" value={open ? "1" : ""} /><Button>{open ? "Sign off anyway" : "Sign off"}</Button></form>;
}
