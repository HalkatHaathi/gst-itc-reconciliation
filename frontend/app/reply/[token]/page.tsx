import { notFound } from "next/navigation";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/native-select";
import { periodLabel } from "@/lib/format";
import { answer } from "./actions";

export const dynamic = "force-dynamic";
export const metadata = { title: "Answer about your GST return", robots: { index: false } };

type Form = { company: string; supplier_name: string; supplier_gstin: string; period: string; until: string; bills: { invoice_no: string; tax: string }[]; last: { answer: string } | null };

export default async function Reply({ params, searchParams }: { params: Promise<{ token: string }>; searchParams: Promise<{ done?: string; error?: string }> }) {
  const { token } = await params;
  const { done, error } = await searchParams;
  if (!/^[\w-]{20,64}$/.test(token)) notFound();
  const r = await fetch(`${process.env.BACKEND_URL}/api/reply/${token}`, { cache: "no-store" });
  if (!r.ok) return <main className="page page-narrow"><h1>This link does not work</h1><p className="lede">It may have expired. Please contact the company that sent it.</p></main>;
  const f: Form = await r.json();
  return (
    <main className="page page-narrow">
      <h1>{f.company} asks about {periodLabel(f.period)}</h1>
      <p className="lede">{f.supplier_name} ({f.supplier_gstin}): these bills are in {f.company}&apos;s books but not in their GSTR-2B. Please tell them where they stand.</p>
      <ul className="mt-4 border-t">{f.bills.map((b) => <li key={b.invoice_no} className="flex justify-between border-b py-2 text-sm"><span className="font-mono">{b.invoice_no}</span><span className="tabular-nums">GST ₹{b.tax}</span></li>)}</ul>
      {done && <p role="status" className="mt-4 font-medium text-good">Thank you. {f.company} can see your answer now.</p>}
      {error && <p role="alert" className="mt-4 font-medium text-bad">{error}</p>}
      <form action={answer} className="mt-6 grid max-w-md gap-4 text-sm">
        <input type="hidden" name="token" value={token} />
        <label className="grid gap-1.5">Your answer<NativeSelect name="answer" defaultValue={f.last?.answer ?? "filed"}>
          <option value="filed">I have already filed these in GSTR-1 or IFF</option><option value="will_file">I will file them</option><option value="not_ours">These are not our bills</option></NativeSelect></label>
        <label className="grid gap-1.5">Date you filed, or will file<Input name="filed_on" type="date" /></label>
        <label className="grid gap-1.5">Bill number as you filed it, if different<Input name="as_filed" maxLength={200} autoComplete="off" /></label>
        <label className="grid gap-1.5">Anything else (optional)<Input name="note" maxLength={1000} autoComplete="off" /></label>
        <div><Button>Send answer</Button></div>
        <p className="text-xs text-muted-foreground">Only {f.company} sees this. The link works until {f.until.split("-").reverse().join("-")} and shows nothing else.</p>
      </form>
    </main>
  );
}
