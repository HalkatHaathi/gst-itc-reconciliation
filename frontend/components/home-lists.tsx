import Link from "next/link";
import { api } from "@/lib/api";
import { periodLabel, rupee, dueDate } from "@/lib/format";
import { openCompany } from "@/app/actions";
import { InviteAnswer } from "@/components/team";
import { ROLE } from "@/lib/roles";
import { Button } from "@/components/ui/button";

type Work = { side: string; id: number; month_id: number; period: string; supplier_name: string; invoice_no: string; tax: string; due_on: string | null; late: boolean };
type Company = { id: number; name: string; gstin: string | null; role: string; current: boolean; period: string | null; status: string | null; safe: string | null; open: number | null };
const day = (d: string) => d.split("-").reverse().join("-");

// What this person was asked to look at, soonest first. This is the reminder: nothing is emailed.
export async function MyWork() {
  const res = await api("/api/work/mine");
  const work: Work[] = res.ok ? await res.json() : [];
  if (!work.length) return null;
  const late = work.filter((w) => w.late).length;
  return (
    <section className="mt-8 border-t pt-6" aria-labelledby="mine">
      <h2 id="mine" className="!mt-0">Given to you ({work.length}){late > 0 && <span className="text-bad">, {late} late</span>}</h2>
      <ul className="mt-2 border-t">{work.slice(0, 20).map((w) => (
        <li key={`${w.side}-${w.id}`} className="flex flex-wrap items-baseline justify-between gap-x-6 border-b py-2 text-sm">
          <Link href={`/months/${w.month_id}?mine=1`}>{w.supplier_name}, bill {w.invoice_no}</Link>
          <span className="tabular-nums">{periodLabel(w.period)} · {rupee(w.tax)}{w.due_on && <span className={w.late ? "font-medium text-bad" : ""}> · {w.late ? "was due" : "by"} {day(w.due_on)}</span>}</span>
        </li>))}</ul>
      {work.length > 20 && <p className="mt-2 text-sm text-muted-foreground">And {work.length - 20} more.</p>}
    </section>
  );
}

// A company that asked this login to join. Nothing there opens until they say yes.
export async function Invites() {
  const res = await api("/api/invites");
  const asked: { id: number; name: string; gstin: string | null; role: string }[] = res.ok ? await res.json() : [];
  if (!asked.length) return null;
  return (
    <section className="mt-8 border-t pt-6" aria-labelledby="asked">
      <h2 id="asked" className="!mt-0">Asked to join</h2>
      <ul className="mt-2 border-t">{asked.map((c) => (
        <li key={c.id} className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 border-b py-3 text-sm">
          <div><p className="font-medium">{c.name}, as {ROLE[c.role] ?? c.role}</p><p className="font-mono text-xs text-muted-foreground">{c.gstin}</p><p className="text-muted-foreground">Say yes only if you know this business.</p></div>
          <InviteAnswer company={c.id} />
        </li>))}</ul>
    </section>
  );
}

export async function Companies() {
  const res = await api("/api/companies");
  const all: Company[] = res.ok ? await res.json() : [];
  if (all.length < 2) return null;
  return (
    <section id="numbers" className="mt-8 border-t pt-6" aria-labelledby="numbers-h">
      <h2 id="numbers-h" className="!mt-0">{all.some((c) => c.current && c.role === "ca") ? "Your clients" : "Your GST numbers"}</h2>
      <ul className="mt-2 border-t">{all.map((c) => (
        <li key={c.id} className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 border-b py-3 text-sm">
          <div><p className="font-medium">{c.name}{c.current && <span className="font-normal text-muted-foreground"> (open now)</span>}</p><p className="font-mono text-xs text-muted-foreground">{c.gstin}</p></div>
          <div className="flex items-center gap-4"><span className="tabular-nums">{!c.period ? "Nothing loaded yet" : <>{periodLabel(c.period)}: {c.safe === null ? "not known yet" : `${rupee(c.safe)} safe to claim`}{c.status === "approved" ? ", signed off" : <>{c.open !== null && `, ${c.open} bill${c.open === 1 ? "" : "s"} open`}, return due {dueDate(c.period).toISOString().slice(0, 10).split("-").reverse().join("-")}</>}</>}</span>
            {!c.current && <form action={openCompany}><input type="hidden" name="company" value={c.id} /><Button size="sm" variant="outline">Open</Button></form>}</div>
        </li>))}</ul>
    </section>
  );
}
