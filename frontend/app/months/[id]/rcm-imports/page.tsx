import { PageHead } from "@/components/viz";
import { Globe } from "lucide-react";
import { rupee } from "@/lib/format";
import Link from "next/link";
import { api } from "@/lib/api";
import { runRcmImports } from "../../../actions";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Button } from "@/components/ui/button";

export const dynamic = "force-dynamic";

type Sheet = {
  period: string; note: string; steps: string; rules: Record<string, { state: string }>;
  imports: { boe_no: string; icegate_date: string; credit_period: string; igst: string; in_books: boolean; note: string | null }[]; imports_igst: string;
  rcm: { book_id: number; invoice_no: string; supplier_name: string; ledger: string; narration: string; tax: string; source: string; p: number | null; rule_key: string | null; state: string; reason: string }[]; rcm_tax: string;
  unmatched_after: number; removed_from_unmatched: number;
};

export default async function RcmImports({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const res = await api(`/api/months/${id}/rcm-imports`);
  if (!res.ok) return <main className="page page-narrow"><p>Could not load this page. <Link href={`/months/${id}`} >Back</Link></p></main>;
  const s: Sheet = await res.json();
  return (
    <main className="page">
      <PageHead icon={Globe}>Imports and reverse charge</PageHead>
      <p className="lede">{s.note}</p>
      <p className="mt-2 text-sm">Notified services list: <strong>{s.rules.rcm_notified_services.state}</strong>. Section 9(4) scope: <strong>{s.rules.rcm_section_9_4.state}</strong>.</p>
      <div className="mt-3 flex flex-wrap justify-end gap-2">
        <form action={runRcmImports}><input type="hidden" name="id" value={id} /><Button variant="outline" size="sm">Find imports and reverse charge in the unmatched list</Button></form>
        
      </div>
      <p className="mt-2 text-sm">Taken out of the unmatched list: <strong>{s.removed_from_unmatched}</strong>. Still unmatched: <strong>{s.unmatched_after}</strong>.</p>

      <h2>Imports: expected credit {rupee(s.imports_igst)} (customs date decides the month)</h2>
      <Table><TableHeader><TableRow><TableHead>Bill of entry</TableHead><TableHead>Customs date</TableHead><TableHead className="text-right">IGST</TableHead><TableHead>Note</TableHead></TableRow></TableHeader><TableBody>{s.imports.map((i) => <TableRow key={i.boe_no} ><TableCell className="py-1 font-mono text-xs">{i.boe_no}</TableCell><TableCell className="whitespace-nowrap">{i.icegate_date}</TableCell><TableCell className="text-right">{rupee(i.igst)}</TableCell><TableCell className="text-xs">{i.note ?? ""}</TableCell></TableRow>)}</TableBody></Table>

      <h2>Reverse charge: tax to pay first {rupee(s.rcm_tax)}</h2>
      <p className="muted">{s.steps}</p>
      <Table><TableHeader><TableRow><TableHead>Invoice</TableHead><TableHead>Ledger</TableHead><TableHead>Narration</TableHead><TableHead className="text-right">Tax</TableHead><TableHead>State and source</TableHead></TableRow></TableHeader><TableBody>{s.rcm.map((r) => <TableRow key={r.book_id} ><TableCell className="py-1 font-mono text-xs">{r.invoice_no}</TableCell><TableCell>{r.ledger}</TableCell><TableCell className="text-xs">{r.narration}</TableCell><TableCell className="text-right">{rupee(r.tax)}</TableCell><TableCell className="text-xs">{r.state} · {r.source}{r.p ? ` · ${(r.p * 100).toFixed(0)}%` : ""}</TableCell></TableRow>)}</TableBody></Table>
    </main>
  );
}
