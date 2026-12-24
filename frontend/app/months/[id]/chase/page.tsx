import { PageHead } from "@/components/viz";
import { Mail } from "lucide-react";
import Link from "next/link";
import { headers } from "next/headers";
import { Card, CardContent } from "@/components/ui/card";
import { api } from "@/lib/api";
import { buildChase, chaseMessage } from "../../../actions";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Button, buttonVariants } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";

export const dynamic = "force-dynamic";

type Item = { id: number; supplier_gstin: string; supplier_name: string; ask_type: string; invoices: { invoice_no: string; tax: string }[]; at_stake: string; risk: number; reasons: string[]; flags: { flag: string; invoices?: string[]; why?: string }[]; feed_state: string };
const ASK: Record<string, string> = { add_invoice: "Ask to add the missing invoice", file_gstr1: "Ask to file GSTR-1", use_iff: "Ask to use the monthly facility", issue_irn: "Ask for an IRN", fix_gstin: "Fix the GSTIN", ask_ca: "Ask the CA (supplier cancelled)" };

type Reply = { answer: string; filed_on: string | null; as_filed: string | null; note: string | null; at: string };
const SAYS: Record<string, string> = { filed: "Already filed on", will_file: "Will file by", not_ours: "Not our bill" };
type Msg = { id: number; chase_item_id: number; body: string; state: string; source: string; problems: string[]; approved_by: string | null; reply_token: string | null; reply_until: string | null; replies: Reply[] | null; log: { event: string; actor: string; role: string; note: string | null }[] };

export default async function Chase({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<{ error?: string }> }) {
  const { id } = await params;
  const { error } = await searchParams;
  const owner = (await (await api("/api/me")).json()).role === "owner";
  const res = await api(`/api/months/${id}/chase`);
  if (!res.ok) return <main className="page page-narrow"><p>Could not load this page. <Link href={`/months/${id}`} >Back</Link></p></main>;
  const c: { banner: string; never: string; state: string; early_alert_day: number; items: Item[] } = await res.json();
  const mres = await api(`/api/months/${id}/chase/messages`);
  const msgs: Msg[] = mres.ok ? (await mres.json()).messages : [];
  const h = await headers();
  const origin = `${h.get("x-forwarded-proto") ?? "http"}://${h.get("host")}`;
  return (
    <main className="page">
      <PageHead icon={Mail}>{owner ? "Messages to suppliers" : "Supplier chase list"}</PageHead>
      <p className="lede">{owner ? "One message for each supplier whose bill has a problem. Read it, change it if you like, then copy it into your own email or messaging app. This app does not send anything." : <>Early alerts are leads, not confirmed filings. Early-alert day {c.early_alert_day}. {c.never} Nothing here is sent to a supplier.</>}</p>
      <div className="mt-3 flex flex-wrap justify-end gap-2 text-sm">
        {!owner && <form action={buildChase}><input type="hidden" name="id" value={id} /><input type="hidden" name="simulate" value="1" /><Button variant="outline" size="sm">Refresh early alerts and build the list</Button></form>}
        <form action={buildChase}><input type="hidden" name="id" value={id} /><Button variant="outline" size="sm">{owner ? "Update the list" : "Rebuild without a new feed"}</Button></form>
        <a href={`/months/${id}/chase/export`} className={buttonVariants({ variant: "outline", size: "sm" })}>Download CSV</a>
      </div>
      {error && <Alert className="mt-3"><AlertDescription>{error}</AlertDescription></Alert>}
      {!owner && <Table ><TableHeader ><TableRow><TableHead>Supplier</TableHead><TableHead>Ask</TableHead><TableHead className="text-right">ITC at stake</TableHead><TableHead className="text-right">Risk</TableHead><TableHead>Why</TableHead><TableHead>Flags</TableHead></TableRow></TableHeader>
        <TableBody>{c.items.map((i) => (
          <TableRow key={i.id} ><TableCell>{i.supplier_name}<div className="font-mono text-xs">{i.supplier_gstin}</div><div className="muted text-xs">{i.invoices.length} invoices: {i.invoices.slice(0, 3).map((x) => x.invoice_no).join(", ")}{i.invoices.length > 3 ? "…" : ""}</div></TableCell>
            <TableCell>{ASK[i.ask_type] ?? i.ask_type}</TableCell><TableCell className="text-right">{i.at_stake}</TableCell><TableCell className="text-right">{(i.risk * 100).toFixed(0)}%</TableCell>
            <TableCell className="text-xs">{i.reasons.join("; ")}</TableCell><TableCell className="text-xs">{i.flags.map((f) => f.flag === "eway_not_checked" ? f.why : `${f.flag.replace(/_/g, " ")}: ${(f.invoices ?? []).join(", ")}`).join(" | ")}</TableCell></TableRow>))}</TableBody></Table>}
      {owner && c.items.length === 0 && <p className="mt-6">No supplier needs a message for this month.</p>}
      {!owner && <h2>Messages</h2>}
      {!owner && <p className="muted">Drafts for you to edit and approve. Nothing is sent from here: copy an approved message into your own email or messaging, then mark it copied.</p>}
      {c.items.filter((i) => i.ask_type !== "ask_ca").map((i) => {
        const mine = msgs.filter((m) => m.chase_item_id === i.id);
        const last = mine[mine.length - 1];
        return (
          <Card key={i.id} className="mt-4"><CardContent>
            <div className="font-medium">{i.supplier_name}</div>
            {owner && <p className="text-sm text-muted-foreground">{ASK[i.ask_type] ?? i.ask_type}. Bill {i.invoices.map((x) => x.invoice_no).join(", ")}, GST ₹{i.at_stake}</p>}
            <form action={chaseMessage} className="mt-1"><input type="hidden" name="id" value={id} /><input type="hidden" name="act" value="draft" /><input type="hidden" name="item" value={i.id} /><Button variant="outline" size="sm">{last ? "Draft again" : "Draft a message"}</Button></form>
            {last && (
              <div className="mt-2">
                <form action={chaseMessage}><input type="hidden" name="id" value={id} /><input type="hidden" name="mid" value={last.id} />
                  <Textarea name="body" defaultValue={last.body} rows={9} disabled={last.state === "approved" || last.state === "copied"} />
                  <p className="mt-1 text-xs">State: <strong>{last.state}</strong> · from {last.source}{last.approved_by ? ` · approved by ${last.approved_by}` : ""}{last.problems.length ? ` · check: ${last.problems.join(", ")}` : " · check passed"}</p>
                  <div className="mt-1 flex flex-wrap items-center gap-2">
                    {(last.state === "draft" || last.state === "edited") && <Button variant="outline" size="sm" name="act" value="edit">Save edit</Button>}
                    {(last.state === "draft" || last.state === "edited") && <Button variant="outline" size="sm" name="act" value="approve">Approve</Button>}
                    {(last.state === "draft" || last.state === "edited") && <Input name="reason" placeholder="Owner or approver: reason to approve despite the check" className="w-72" />}
                    {last.state === "approved" && <Button variant="outline" size="sm" name="act" value="copied">I copied it to send</Button>}
                  </div>
                </form>
                {last.reply_token && <p className="mt-2 text-sm [overflow-wrap:anywhere]">Add this link to the message so the supplier can answer without signing in. It shows only these bills and works until {last.reply_until?.split("-").reverse().join("-")}: <code className="select-all">{origin}/reply/{last.reply_token}</code></p>}
                {last.replies && <ul className="mt-2 text-sm">{last.replies.map((r, k) => <li key={k}><strong className="font-medium">Supplier says:</strong> {SAYS[r.answer]}{r.filed_on && ` ${r.filed_on.split("-").reverse().join("-")}`}{r.as_filed && `, as bill ${r.as_filed}`}{r.note && `. "${r.note}"`} <span className="text-muted-foreground">({r.at.slice(0, 10)}). Check it against the next GSTR-2B.</span></li>)}</ul>}
                <ul className="mt-1 text-xs text-muted-foreground">{last.log.map((e, k) => <li key={k}>{e.event} by {e.actor} ({e.role}){e.note ? `: ${e.note}` : ""}</li>)}</ul>
              </div>
            )}
          </CardContent></Card>
        );
      })}
    </main>
  );
}
