import { can } from "@/lib/roles";
import { PageHead, Stat } from "@/components/viz";
import { FileText, FileUp, GitBranch, History, Scale, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { api } from "@/lib/api";
import { savePolicy, uploadPolicyDoc, uploadPolicyFile } from "../actions";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Chip } from "@/components/chip";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { NativeSelect } from "@/components/ui/native-select";

export const dynamic = "force-dynamic";

type Q = { key: string; text: string; effect: string; kind: string; choices?: string[]; law: boolean };
type Check = { key: string; rule_key: string; state: string; reason: string; policy_value: unknown };
type View = { version: number; entries: Record<string, unknown>; questions: Q[]; checks: Check[] };
type Ver = { version: number; reason: string; by: string; role: string; at: string; changed: string[] };
type Doc = { id: number; title: string; uploaded_at: string; current: boolean };

const show = (v: unknown) => (v === undefined || v === null ? "" : Array.isArray(v) ? v.join(", ") : typeof v === "object" ? ("day" in v && "month" in v ? `${v.day}-${v.month}` : JSON.stringify(v)) : String(v));
const KINDS: [string, string][] = [["NONE", "Ordinary business purchase"], ["FOOD_BEVERAGE", "Food and drinks"], ["MOTOR_VEHICLE", "Cars"], ["CLUB_MEMBERSHIP", "Club or gym"], ["CONSTRUCTION", "Building or renovating property"], ["PERSONAL", "Personal use"]];
const CHOICE: Record<string, string> = { accept_verified_only: "Clear matches may be accepted together", review_all: "Every record is reviewed one at a time" };
const HINT: Record<string, string> = { number: "a number", list: "separate with commas, for example FOOD_BEVERAGE", json: "day and month, for example 30-9" };

// Name on the left, what it means on the right, with room for three more.
function Pairs({ q, cur, disabled }: { q: Q; cur: Record<string, string>; disabled: boolean }) {
  const rows = [...Object.entries(cur), ...(disabled ? [] : [["", ""], ["", ""], ["", ""]])], ledger = q.key === "ledger_category_map";
  return (
    <div className="mt-1.5 grid gap-1.5">
      <input type="hidden" name="map" value={q.key} /><input type="hidden" name={`was:${q.key}`} value={JSON.stringify(cur)} />
      {rows.map(([k, x], i) => (
        <div key={i} className="grid grid-cols-2 gap-1.5">
          <Input name={`k:${q.key}`} defaultValue={k} disabled={disabled} aria-label={ledger ? "Ledger name" : "Supplier GSTIN"} placeholder={ledger ? "Ledger name" : "Supplier GSTIN"} />
          {ledger ? <NativeSelect name={`v:${q.key}`} defaultValue={x} disabled={disabled} aria-label="Category"><option value="">Category…</option>{x && !KINDS.some(([c]) => c === x) && <option value={x}>{x} (not used)</option>}{KINDS.map(([c, l]) => <option key={c} value={c}>{l}</option>)}</NativeSelect>
            : <Input name={`v:${q.key}`} defaultValue={x} disabled={disabled} aria-label="Note" placeholder="Note" />}
        </div>))}
      {!rows.length && <p className="text-muted-foreground">Not set</p>}
    </div>
  );
}

export default async function Policy({ searchParams }: { searchParams: Promise<{ error?: string; saved?: string }> }) {
  const { error, saved } = await searchParams;
  const me = await (await api("/api/me")).json();
  const get = async (u: string) => (await api(u)).json();
  const v: View = await get("/api/policy");
  const versions: Ver[] = await get("/api/policy/versions");
  const docs: Doc[] = await get("/api/policy/documents");
  const canEdit = can(me.role, "approver");
  const flag = (k: string) => v.checks.find((c) => c.key === k);
  const ask = (k: string) => v.questions.find((q) => q.key === k)?.text ?? k;
  return (
    <main className="page">
      <PageHead icon={ShieldCheck}>Company policy</PageHead>
      <p className="lede">How your company handles credit. Each answer says what it changes. The law always comes first. {canEdit ? "" : "Only the owner or an approver can change it."}</p>
      {error && <p role="alert" className="mt-4 text-sm font-medium text-bad">{error}</p>}
      {saved && <p role="status" className="mt-4 text-sm font-medium text-good">Saved.</p>}
      <div className="mt-6 grid grid-cols-3 gap-6 border-t pt-6 md:max-w-xl">
        <Stat icon={GitBranch} label="Version" value={v.version || "–"} />
        <Stat icon={Scale} label="Law checks" value={v.checks.length} />
        <Stat icon={FileText} label="Documents" value={docs.length} />
      </div>

      {v.checks.length > 0 && (
        <section className="mt-6 border-t pt-6 text-sm">
          <h2 className="!mt-0 flex items-center gap-2"><Scale className="size-5 text-brand" aria-hidden />Checked against the law</h2>
          {v.checks.map((c) => <p key={c.key} className="mt-2 flex flex-wrap items-baseline gap-2"><Chip>{c.state}</Chip><span className="font-medium">{ask(c.key)}</span><span className="text-muted-foreground">{c.reason}</span></p>)}
        </section>
      )}

      <h2 className="flex items-center gap-2"><ShieldCheck className="size-5 text-brand" aria-hidden />Your answers</h2>
      <form action={savePolicy} className="mt-3 grid gap-x-10 gap-y-5 border-t pt-6 md:grid-cols-2">
        {v.questions.map((q) => {
          const c = flag(q.key);
          const cur = show(v.entries[q.key]);
          if (q.kind === "map") return (
            <div key={q.key} role="group" aria-label={q.text} className="text-sm"><span className="font-medium">{q.text}</span><p className="text-xs text-muted-foreground">{q.effect}</p>
              <Pairs key={cur} q={q} cur={(v.entries[q.key] ?? {}) as Record<string, string>} disabled={!canEdit} /></div>);
          return (
            <label key={q.key} className="text-sm">
              <span className="font-medium">{q.text}</span>{q.law && <span className="ml-2 text-xs text-muted-foreground">interacts with law</span>}
              {c && <span className="ml-2 text-xs font-medium text-warn">{c.state}</span>}
              <input type="hidden" name={`kind:${q.key}`} value={q.kind} />
              <input type="hidden" name={`was:${q.key}`} value={cur} />
              <span className="mb-1.5 block text-xs text-muted-foreground">{q.effect}</span>
              {q.kind === "choice" ? (
                <NativeSelect name={`a:${q.key}`} defaultValue={cur} disabled={!canEdit}><option value="">(not set)</option>{q.choices!.map((x) => <option key={x} value={x}>{CHOICE[x] ?? x}</option>)}</NativeSelect>
              ) : q.kind === "bool" ? (
                <NativeSelect name={`a:${q.key}`} defaultValue={cur} disabled={!canEdit}><option value="">(not set)</option><option value="true">Yes</option><option value="false">No</option></NativeSelect>
              ) : (
                <Input name={`a:${q.key}`} defaultValue={cur} disabled={!canEdit} placeholder={HINT[q.kind]} />
              )}
            </label>
          );
        })}
        {canEdit && (
          <div className="flex gap-2 md:col-span-2">
            <Input name="reason" required placeholder="Why this change?" className="flex-1 rounded border border-border px-2 py-1 text-sm" />
            <Button>Save as a new version</Button>
          </div>
        )}
      </form>

      <h2 className="flex items-center gap-2"><FileText className="size-5 text-brand" aria-hidden />Documents</h2>
      <p className="muted">Uploaded documents are split into passages and indexed for search, for your company alone. A new upload with the same title replaces the older one.</p>
      <ul className="mt-2 text-sm">{docs.map((d) => <li key={d.id}>{d.title} <span className="muted text-xs">{d.uploaded_at.slice(0, 10)}{d.current ? "" : " (replaced)"}</span></li>)}</ul>
      {canEdit && (
        <div className="mt-4 grid max-w-3xl gap-8 md:grid-cols-2">
          <form action={uploadPolicyFile} className="flex flex-col gap-2 text-sm">
            <span className="font-medium">Upload a file</span>
            <Input name="title" placeholder="Title (optional, defaults to the file name)" />
            <input type="file" name="file" required accept=".pdf,.docx,.txt,.md,.csv" aria-label="Policy file" className="block w-full cursor-pointer rounded-[4px] border border-dashed border-input bg-card p-3 text-sm text-muted-foreground file:mr-3 file:cursor-pointer file:rounded-[3px] file:border file:border-input file:bg-background file:px-3 file:py-1.5 file:text-sm file:font-medium file:text-foreground hover:bg-muted" />
            <p className="text-xs text-muted-foreground">PDF, Word (.docx), text or CSV, up to 10 MB. Scanned pages with no text are not read.</p>
            <Button variant="outline" size="sm" className="self-start"><FileUp />Upload and index</Button>
          </form>
          <form action={uploadPolicyDoc} className="flex flex-col gap-2 text-sm">
            <span className="font-medium">Or paste text</span>
            <Input name="title" required placeholder="Title" />
            <Textarea name="text" required rows={4} placeholder="Paste the policy text" />
            <Button variant="outline" size="sm" className="self-start">Index text</Button>
          </form>
        </div>
      )}

      <h2 className="flex items-center gap-2"><History className="size-5 text-brand" aria-hidden />History</h2>
      <Table ><TableHeader ><TableRow><TableHead>Version</TableHead><TableHead>Changed</TableHead><TableHead>Why</TableHead><TableHead>By</TableHead><TableHead>When</TableHead></TableRow></TableHeader>
        <TableBody>{versions.map((x) => <TableRow key={x.version} ><TableCell>{x.version}</TableCell><TableCell className="text-xs">{x.changed.map(ask).join(" · ")}</TableCell><TableCell>{x.reason}</TableCell><TableCell>{x.by} ({x.role})</TableCell><TableCell className="text-xs">{x.at.slice(0, 16).replace("T", " ")}</TableCell></TableRow>)}</TableBody></Table>
    </main>
  );
}
