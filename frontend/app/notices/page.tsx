import { PageHead, Stat } from "@/components/viz";
import { AlarmClock, CircleAlert, FilePlus2, FileText, Inbox } from "lucide-react";
import { periodLabel } from "@/lib/format";
import Link from "next/link";
import { api } from "@/lib/api";
import { addNotice } from "../actions";
import { NoticeUpload } from "@/components/notice-upload";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/native-select";
import { cn } from "@/lib/utils";

export const dynamic = "force-dynamic";

type N = { id: number; type: string; period: string; head: string; deadline: string | null; days_left: number | null; overdue: boolean; countdown: string };

const headLabel = (h: string) => (h === "total" ? "Total" : h.toUpperCase());

export default async function Notices({ searchParams }: { searchParams: Promise<{ error?: string }> }) {
  const { error } = await searchParams;
  const [nr, mr] = await Promise.all([api("/api/notices"), api("/api/months")]);
  const notices: N[] = nr.ok ? await nr.json() : [];
  const months: { id: number; period: string }[] = mr.ok ? await mr.json() : [];
  const overdue = notices.filter((n) => n.overdue).length;
  const soon = notices.filter((n) => !n.overdue && n.days_left !== null && n.days_left <= 7).length;
  return (
    <main className="page">
      <PageHead icon={FileText} lede="Record a notice about excess credit. Credit claimed is recomputed against the portal copy, month by month, and the invoices behind the difference are named.">Notices</PageHead>

      <div className="flex flex-wrap gap-x-14 gap-y-6 border-b py-8">
        <Stat icon={Inbox} label="Notices" value={notices.length} />
        <Stat icon={AlarmClock} label="Due within 7 days" value={soon} tone={soon ? "text-warn" : undefined} />
        <Stat icon={CircleAlert} label="Overdue" value={overdue} tone={overdue ? "text-bad" : undefined} />
      </div>
      {error && <Alert className="mt-4"><AlertDescription>{error}</AlertDescription></Alert>}

      <div className="grid grid-cols-1 gap-12 pt-8 lg:grid-cols-[minmax(0,1fr)_340px]">
        <section aria-labelledby="all-notices">
          <h2 id="all-notices" className="!mt-0 mb-3 flex items-center gap-2"><Inbox className="size-5 text-brand" aria-hidden />All notices</h2>
          <Table><TableHeader><TableRow><TableHead>Notice</TableHead><TableHead>Month</TableHead><TableHead>Tax head</TableHead><TableHead>Deadline</TableHead><TableHead>Countdown</TableHead></TableRow></TableHeader>
            <TableBody>{notices.map((n) => (<TableRow key={n.id}><TableCell><Link className="font-medium text-brand underline-offset-4 hover:underline" href={`/notices/${n.id}`}>{n.type} #{n.id}</Link></TableCell><TableCell>{periodLabel(n.period)}</TableCell><TableCell>{headLabel(n.head)}</TableCell><TableCell className="tabular-nums">{n.deadline ?? "none"}</TableCell><TableCell className={cn("whitespace-normal", n.overdue && "font-medium text-bad")}>{n.countdown}</TableCell></TableRow>))}</TableBody></Table>
        </section>

        <section aria-labelledby="new-notice" className="lg:border-l lg:pl-10">
          <h2 id="new-notice" className="!mt-0 mb-3 flex items-center gap-2"><FilePlus2 className="size-5 text-brand" aria-hidden />Upload notice PDFs</h2>
          <NoticeUpload />
          <h2 className="!mt-10 mb-3 border-t pt-6">Or record one by hand</h2>
          {months.length === 0 ? (
            <p className="text-sm text-muted-foreground">A notice is checked against a loaded month. <Link href="/intake" className="text-brand underline underline-offset-4">Load books first</Link>.</p>
          ) : (
            <form action={addNotice} className="grid gap-4">
              <label>Type<NativeSelect name="type"><option value="DRC-01C">DRC-01C: credit claimed is more than available</option><option value="ASMT-10">ASMT-10: scrutiny of the return</option><option value="DRC-01">DRC-01: demand (show cause)</option></NativeSelect></label>
              <label>Month<NativeSelect name="month_id">{months.map((m) => <option key={m.id} value={m.id}>{periodLabel(m.period)}</option>)}</NativeSelect></label>
              <label>Tax head<NativeSelect name="head">{["total", "igst", "cgst", "sgst"].map((h) => <option key={h} value={h}>{headLabel(h)}</option>)}</NativeSelect></label>
              <label>Excess stated in the notice<Input name="stated_excess" inputMode="decimal" /></label>
              <label>Served on<Input name="served_on" type="date" /></label>
              <label>Reply deadline (from the notice)<Input name="deadline" type="date" /></label>
              <Button><FilePlus2 />Add and recompute</Button>
              <p className="text-xs text-muted-foreground">Nothing is filed or replied to from here.</p>
            </form>
          )}
        </section>
      </div>
    </main>
  );
}
