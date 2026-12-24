"use client";
import { useState, useTransition } from "react";
import Link from "next/link";
import { FileCheck2, FileSpreadsheet, ScanText } from "lucide-react";
import { loadBill, loadBooks, loadPayments, loadStatement, type Loaded } from "@/app/actions";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/native-select";

const FIELD: Record<string, string> = {
  supplier_name: "Supplier name", supplier_gstin: "Supplier GSTIN", invoice_no: "Bill number", invoice_date: "Bill date", taxable: "Amount before tax",
  igst: "IGST", cgst: "CGST", sgst: "SGST", total: "Total", ledger: "Expense head (ledger)", narration: "What was bought (description)", doc_type: "Kind: bill or credit note",
};
const PICK = "block w-full cursor-pointer rounded-[4px] border border-dashed border-input bg-card p-3 text-sm text-muted-foreground file:mr-3 file:cursor-pointer file:rounded-[3px] file:border file:border-input file:bg-background file:px-3 file:py-1.5 file:text-sm file:font-medium file:text-foreground hover:bg-muted";
const BLANK = "data:text/csv;charset=utf-8," + encodeURIComponent("Supplier name,GSTIN,Invoice no,Invoice date,Taxable value,IGST,CGST,SGST,Total,Ledger,Narration\n");

function Answer({ r }: { r: Loaded | null }) {
  if (!r || r.columns) return null;
  if (r.error) return <Alert role="alert" className="mt-4"><AlertDescription className="text-bad">{r.error}</AlertDescription></Alert>;
  return (
    <Alert role="status" className="mt-4 border-good/30 bg-good/10"><AlertDescription className="text-good">
      {r.done} {!!r.waiting && <><a href="#waiting">{r.waiting} need{r.waiting === 1 ? "s" : ""} a quick check below</a>. </>}<Link href="/">See where you stand</Link>
    </AlertDescription></Alert>
  );
}

// The file stays chosen while the person names columns, so nobody has to pick it twice.
function useUpload(action: (f: FormData) => Promise<Loaded>) {
  const [busy, start] = useTransition();
  const [r, setR] = useState<Loaded | null>(null);
  const [last, setLast] = useState<FormData | null>(null);
  const go = (f: FormData) => start(async () => {
    setLast(f);
    try { setR(await action(f)); } catch { setR({ error: "The upload did not go through. Check your connection and that the file is under 8 MB, then try again." }); }
  });
  return { busy, r, last, go };
}

const submit = (go: (f: FormData) => void) => (e: React.FormEvent<HTMLFormElement>) => { e.preventDefault(); go(new FormData(e.currentTarget)); };

export function PaymentsUpload() {
  const pay = useUpload(loadPayments);
  return (
    <form onSubmit={submit(pay.go)} className="mt-4 grid max-w-xl gap-4 text-sm">
      <input type="hidden" name="period" value="" />
      <label className="grid gap-1.5">Payments file (.xlsx or .csv) <input type="file" name="file" accept=".csv,.xlsx" required className={PICK} /></label>
      <p className="text-xs text-muted-foreground">One line per payment, with columns for bill number, payment date and amount paid, and the supplier&apos;s GSTIN if two suppliers use the same numbers.</p>
      <div><Button variant="outline" disabled={pay.busy}>{pay.busy ? "Reading…" : "Upload payments"}</Button></div>
      <Answer r={pay.r} />
    </form>
  );
}

export function Uploads({ period }: { period: string }) {
  const [month, setMonth] = useState(period);
  const books = useUpload(loadBooks), bill = useUpload(loadBill), st = useUpload(loadStatement);
  const cols = books.r?.columns;
  return (
    <>
      <label className="mt-6 grid gap-1.5">Which month? <Input type="month" value={month} onChange={(e) => setMonth(e.target.value)} required className="w-48" /></label>
      <div className="mt-6 grid gap-x-12 gap-y-8 border-t pt-6 lg:grid-cols-2">
        <section aria-labelledby="s1">
          <h2 id="s1" className="!mt-0 flex items-center gap-2"><FileSpreadsheet className="size-5 text-brand" aria-hidden />1. Your purchase bills</h2>
          <p className="muted text-sm">Your list of bills as Excel (.xlsx) or CSV. From Tally: open the Purchase Register (or Day Book) for the month, press Export, and choose Excel or XML. Purchase returns are read as credit notes. No list yet? <a href={BLANK} download="purchase-bills.csv">Download a blank sheet</a> and fill one line per bill.</p>
          <form onSubmit={submit(books.go)} className="mt-4 grid gap-4 text-sm">
            <input type="hidden" name="period" value={month} />
            <label className="grid gap-1.5">File <input type="file" name="file" accept=".csv,.xlsx,.xml,.json,.txt" required className={PICK} /></label>
            <div><Button disabled={books.busy}>{books.busy ? "Reading…" : "Upload bills"}</Button></div>
          </form>
          <Answer r={books.r} />
          {cols && (
            <form className="mt-6 border-t pt-4 text-sm" onSubmit={submit((f) => { f.set("file", books.last!.get("file")!); f.set("period", String(books.last!.get("period"))); books.go(f); })}>
              <p className="font-medium">Tell us what each column is. You are asked once; next month it is remembered. If CGST, SGST or IGST is split over several columns, choose it for each: they are added up.</p>
              {!!books.r?.missing?.length && <p className="mt-1 text-bad">Still needed: {books.r.missing.map((m) => FIELD[m] ?? m).join(", ")}.</p>}
              <ul className="mt-3 grid gap-2">{cols.map((c) => (
                <li key={c.header}><label className="grid grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)] items-center gap-3 font-normal"><span className="truncate">{c.header}</span>
                  <NativeSelect name={`col:${c.header}`} defaultValue={c.field ?? "ignore"}><option value="ignore">Not needed</option>{books.r!.fields!.map((f) => <option key={f} value={f}>{FIELD[f] ?? f}</option>)}</NativeSelect></label></li>))}</ul>
              <Button className="mt-4" disabled={books.busy}>{books.busy ? "Loading…" : "Save and upload"}</Button>
            </form>
          )}
          <h3 className="!mt-8 flex items-center gap-2"><ScanText className="size-4" aria-hidden />Or add one bill from a photo or PDF</h3>
          <form onSubmit={submit(bill.go)} className="mt-2 grid gap-4 text-sm">
            <input type="hidden" name="period" value={month} />
            <label className="grid gap-1.5">Photo or PDF <input type="file" name="file" accept="image/jpeg,image/png,application/pdf" required className={PICK} /></label>
            <div><Button variant="outline" disabled={bill.busy}>{bill.busy ? "Reading, about 10 seconds…" : "Read this bill"}</Button></div>
          </form>
          <Answer r={bill.r} />
          <p className="mt-3 text-xs text-muted-foreground">The bill is sent to an AI service to be read, and kept only in your own records. A scanned PDF cannot be read; take a photo instead.</p>
        </section>
        <section aria-labelledby="s2">
          <h2 id="s2" className="!mt-0 flex items-center gap-2"><FileCheck2 className="size-5 text-brand" aria-hidden />2. Your GSTR-2B</h2>
          <p className="muted text-sm">This is the government&apos;s list of what your suppliers reported for you. Without it nobody can say what is safe to claim.</p>
          <ol className="mt-3 list-decimal space-y-1 pl-5 text-sm">
            <li>Sign in at <a href="https://www.gst.gov.in/" target="_blank" rel="noreferrer">gst.gov.in</a> and open the Returns Dashboard.</li>
            <li>Choose the month, find GSTR-2B and press Download.</li>
            <li>Take the JSON or the Excel file. If it comes as a ZIP, open it first.</li>
          </ol>
          <form onSubmit={submit(st.go)} className="mt-4 grid gap-4 text-sm">
            <input type="hidden" name="period" value={month} />
            <label className="grid gap-1.5">GSTR-2B file <input type="file" name="file" accept=".json,.xlsx" required className={PICK} /></label>
            <div><Button disabled={st.busy}>{st.busy ? "Comparing…" : "Upload GSTR-2B"}</Button></div>
          </form>
          <Answer r={st.r} />
          <p className="mt-3 text-xs text-muted-foreground">Uploading a newer copy for the same month replaces the old one. Your decisions are kept.</p>
        </section>
      </div>
    </>
  );
}
