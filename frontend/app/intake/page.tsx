import { PageHead } from "@/components/viz";
import { Upload, UserCheck } from "lucide-react";
import { api } from "@/lib/api";
import { Uploads } from "@/components/uploads";
import { decideIntakeRow, rejectKnown } from "../actions";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Popup } from "@/components/popup";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/native-select";

export const dynamic = "force-dynamic";

type PField = { name: string; value: string | null; trust: number; bbox: number[] | null; validation: string[]; review_state: string };
type PRow = { image_id: number; fields: PField[] };
type Row = { id: number; file: string; period: string; row_no: number; raw: Record<string, string>; flags: string[]; record: Record<string, string | null> };

const FIELD_LABEL: [string, string][] = [
  ["supplier_name", "Supplier name"], ["supplier_gstin", "Supplier GSTIN"], ["invoice_no", "Invoice number"], ["invoice_date", "Invoice date"],
  ["taxable", "Taxable"], ["igst", "IGST"], ["cgst", "CGST"], ["sgst", "SGST"], ["total", "Total"],
];
const REASON: Record<string, string> = {
  gstin_missing: "No supplier GSTIN. Type it, or UNREGISTERED if the supplier has none, as for a customs import.",
  gstin_invalid: "The GSTIN fails its check digit. Copy it again from the bill.",
  invoice_no_missing: "No invoice number.",
  date_unreadable: "The date could not be read.",
  date_outside_window: "The date is after this month or far before it. Fix it, or load the bill into the right month.",
  already_in_books: "This bill is already in your books, or the same line is already waiting here. Reject it unless it really is a different bill.",
  total_mismatch: "Taxable plus tax does not equal the total.",
};
const reason = (flag: string) => {
  if (REASON[flag]) return REASON[flag];
  const name = (f: string) => FIELD_LABEL.find(([k]) => k === f)?.[1] ?? f;
  if (flag.startsWith("date_order:")) return `The day and month may be swapped: this could also be ${flag.slice(11)}. Compare it with the bill, and correct the date if needed.`;
  if (flag.startsWith("low_trust:")) return `${name(flag.slice(10))}: the reading is doubtful. Compare it with the bill.`;
  if (flag.startsWith("not_tax_invoice:")) return `This looks like a ${flag.slice(16).replace(/_/g, " ")}, not a tax invoice. Usually reject it.`;
  if (flag.endsWith("_unreadable")) return `${name(flag.slice(0, -11))} could not be read.`;
  if (flag.endsWith("_too_large")) return `${name(flag.slice(0, -10))} is too large to be right.`;
  if (flag.endsWith("_negative")) return `${name(flag.slice(0, -9))} is negative while other amounts are not. Fix the sign, or choose credit note.`;
  return flag.replace(/_/g, " ");
};

// Before this month is over there is no GSTR-2B for it, so start on the month that just ended.
const lastMonth = () => { const d = new Date(); return new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() - 1, 1)).toISOString().slice(0, 7); };

export default async function Intake({ searchParams }: { searchParams: Promise<{ error?: string; period?: string }> }) {
  const sp = await searchParams;
  const review: Row[] = await (await api("/api/intake/review")).json();
  const photos: Record<number, PRow> = {};
  for (const r of review) {
    if (r.raw && (r.raw as Record<string, unknown>).image_id) {
      const f = await api(`/api/intake/rows/${r.id}/fields`);
      if (f.ok) photos[r.id] = await f.json();
    }
  }
  const known = review.filter((r) => r.flags.length === 1 && r.flags[0] === "already_in_books").length;
  return (
    <main className="page">
      <PageHead icon={Upload}>Upload bills and GSTR-2B</PageHead>
      <p className="lede">Two files a month: what you bought, and what your suppliers told the government. They are compared as soon as both are here. Nothing is filed.</p>
      <Uploads period={/^\d{4}-\d{2}$/.test(sp.period ?? "") ? sp.period! : lastMonth()} />
      {sp.error && <Alert className="mt-8" role="alert"><AlertDescription className="text-bad">{sp.error}</AlertDescription></Alert>}
      <h2 id="waiting" className="flex items-center gap-2"><UserCheck className="size-5 text-brand" aria-hidden />Needs a quick check ({review.length})</h2>
      {review.length === 0 && <p className="muted text-sm">Nothing waiting. Rows that fail a check will appear here for you to accept or reject.</p>}
      {review.length > 0 && <p className="text-sm text-muted-foreground">Compare each row with the bill. It reaches your books only when its values pass the checks.</p>}
      {known > 1 && <form action={rejectKnown} className="mt-3 flex flex-wrap items-center gap-3 text-sm"><span>{known} of these are bills you already have.</span><Button variant="outline" size="sm">Reject all {known}</Button></form>}
      {review.length > 0 && (
      <Table>
        <TableHeader><TableRow><TableHead>From</TableHead><TableHead>What was read</TableHead><TableHead>What is wrong</TableHead><TableHead>Decision</TableHead></TableRow></TableHeader>
        <TableBody>{review.map((r) => {
          const photo = photos[r.id];
          const doubtful = r.flags.some((f) => f.startsWith("low_trust:") || f.startsWith("not_tax_invoice:"));
          return (
            <TableRow key={r.id}>
              <TableCell className="text-xs">{r.file}{photo ? (/\.pdf$/i.test(r.file) ? <div><a href={`/intake/image/${photo.image_id}`} target="_blank">Open the bill</a></div> : <img src={`/intake/image/${photo.image_id}`} alt={`Bill ${r.file}`} className="mt-1 max-h-32" />) : <div className="text-muted-foreground">Row {r.row_no}</div>}</TableCell>
              <TableCell className="text-xs">{FIELD_LABEL.map(([k, label]) => <div key={k}><span className="text-muted-foreground">{label}:</span> {r.record[k] === null || r.record[k] === "" ? <span className="text-bad">blank</span> : r.record[k]}</div>)}</TableCell>
              <TableCell className="text-xs text-bad"><ul className="grid gap-1">{r.flags.map((f) => <li key={f}>{reason(f)}</li>)}</ul></TableCell>
              <TableCell>
                <div className="flex flex-wrap items-center gap-2">
                  <Popup id={`row-${r.id}`} label="Review" title={`${r.file}, row ${r.row_no}`} variant="default">
                    {photo && !/\.pdf$/i.test(r.file) && <img src={`/intake/image/${photo.image_id}`} alt="Bill" className="mb-3 max-h-72 w-full object-contain" />}
                    <ul className="mb-3 list-disc pl-4 text-xs text-bad">{r.flags.map((f) => <li key={f}>{reason(f)}</li>)}</ul>
                    <form action={decideIntakeRow} className="grid gap-3">
                      <input type="hidden" name="row" value={r.id} />
                      {FIELD_LABEL.map(([k, label]) => <label key={k} className="grid gap-1">{label}<Input name={k} defaultValue={r.record[k] ?? ""} /></label>)}
                      <label className="grid gap-1">Kind<NativeSelect name="doc_type" defaultValue={r.record.doc_type ?? "invoice"}><option value="invoice">Bill</option><option value="credit_note">Credit note or return (lowers the claim)</option><option value="debit_note">Extra charge from the supplier</option></NativeSelect></label>
                      {doubtful && <label className="flex items-start gap-2 font-normal"><input type="checkbox" name="checked" required className="mt-1" />I compared these with the bill and it is a tax invoice</label>}
                      <Button size="sm" name="decision" value="accept">Accept into books</Button>
                    </form>
                  </Popup>
                  <form action={decideIntakeRow}><input type="hidden" name="row" value={r.id} /><Button variant="outline" size="sm" name="decision" value="reject">Reject</Button></form>
                </div>
              </TableCell>
            </TableRow>
          );
        })}</TableBody>
      </Table>
      )}
    </main>
  );
}
