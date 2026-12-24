"use client";
import { useActionState } from "react";
import { addCompany, answerInvite, teamStep, type Told } from "@/app/actions";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/native-select";
import { Popup } from "@/components/popup";
import { ROLE } from "@/lib/roles";

const DOES: Record<string, string> = {
  executive: "Loads bills, fixes entries, talks to suppliers", approver: "All of that, and signs the month off", ca: "Checks the tax rules and what can be claimed", owner: "Everything, and adds people", auditor: "Looks at bills, months, notices and the history log, and changes nothing",
};
type Person = { user_id: number; email: string; role: string; waiting: boolean; invited: boolean; months: string[] };

const Months = ({ value }: { value?: string[] }) => <label className="grid gap-1.5 text-sm">Months an auditor may see<Input name="months" defaultValue={value?.join(", ")} placeholder="2026-10, 2026-11 (empty: every month)" autoComplete="off" /></label>;

function Said({ s }: { s: Told }) {
  if (s.error) return <Alert role="alert" className="mt-4"><AlertDescription className="text-bad">{s.error}</AlertDescription></Alert>;
  if (!s.done) return null;
  return <Alert role="status" className="mt-4 border-good/30 bg-good/10"><AlertDescription className="text-good">{s.done}{s.password && <> <code className="font-mono text-base font-semibold text-foreground select-all">{s.password}</code> It is shown only once. They choose their own password when they first sign in.</>}{s.code && <> <code className="font-mono text-base font-semibold text-foreground select-all">{s.code}</code> It is shown only once.</>}</AlertDescription></Alert>;
}

const Roles = ({ value }: { value?: string }) => <NativeSelect name="role" defaultValue={value ?? "executive"} aria-label="Role">{["executive", "approver", "ca", "auditor", "owner"].map((r) => <option key={r} value={r}>{ROLE[r]}</option>)}</NativeSelect>;

export function Team({ people, mine, runs }: { people: Person[]; mine: string; runs: boolean }) {
  const [said, act, busy] = useActionState(teamStep, {});
  return (
    <>
      <Said s={said} />
      <ul className="mt-4 border-t">{people.map((p) => (
        <li key={p.user_id} className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 border-b py-3">
          <div className="min-w-0"><p className="font-medium break-words">{p.email}{p.email === mine && <span className="font-normal text-muted-foreground"> (you)</span>}</p>
            <p className="text-sm text-muted-foreground">{ROLE[p.role] ?? p.role}. {DOES[p.role]}.{p.role === "auditor" && (p.months.length ? ` Sees ${p.months.join(", ")}.` : " Sees every month.")}{p.invited ? " Asked to join; waiting for their yes." : p.waiting ? " Has not signed in yet." : ""}</p></div>
          {runs && p.email !== mine && <Popup id={`p-${p.user_id}`} label="Change" title={p.email}>
            <form action={act} className="grid gap-3">
              <input type="hidden" name="user" value={p.user_id} /><input type="hidden" name="email" value={p.email} />
              <label className="grid gap-1">Role<Roles key={p.role} value={p.role} /></label>
              <Months value={p.months} />
              <Button size="sm" name="act" value="role" disabled={busy}>Save role</Button>
              {p.role !== "owner" && <Button size="sm" variant="outline" name="act" value="password" disabled={busy}>New one-time password</Button>}
              <Button size="sm" variant="outline" name="act" value="remove" disabled={busy} className="text-bad">Remove from the team</Button>
              <p className="text-xs text-muted-foreground">Removing ends their access at once. What they did stays on the record.</p>
            </form></Popup>}
        </li>))}</ul>
      {runs && <form action={act} className="mt-6 grid gap-3 sm:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)_auto] sm:items-end">
        <label className="grid gap-1.5 text-sm">Email<Input name="email" type="email" required autoComplete="off" /></label>
        <label className="grid gap-1.5 text-sm">Role<Roles /></label>
        <Button name="act" value="add" disabled={busy}>Add person</Button>
        <div className="sm:col-span-2"><Months /></div>
      </form>}
    </>
  );
}

export function AddCompany() {
  const [said, act, busy] = useActionState(addCompany, {});
  return (
    <form action={act} className="mt-3 grid max-w-xl gap-4 text-sm">
      <label className="grid gap-1.5">Name for it, such as the branch or state<Input name="business" required minLength={2} maxLength={120} /></label>
      <label className="grid gap-1.5">GSTIN<Input name="gstin" required maxLength={20} autoCapitalize="characters" spellCheck={false} /></label>
      <label className="grid gap-1.5">How does it pay GST?<NativeSelect name="registration"><option value="regular">Regular: files GSTR-3B</option><option value="composition">Composition scheme</option></NativeSelect></label>
      <label className="grid gap-1.5">Does it sell anything with no GST on it?<NativeSelect name="sells_exempt"><option value="no">No</option><option value="yes">Yes, or not sure</option></NativeSelect></label>
      {said.error && <p role="alert" className="font-medium text-bad">{said.error}</p>}
      <div><Button variant="outline" disabled={busy}>Add this GST number</Button></div>
    </form>
  );
}

export function InviteAnswer({ company }: { company: number }) {
  const [said, act, busy] = useActionState(answerInvite, {});
  return (
    <form action={act} className="flex flex-wrap items-end gap-2"><input type="hidden" name="company" value={company} />
      <label className="grid gap-1.5">Join code from them<Input name="code" required autoComplete="off" spellCheck={false} /></label>
      <Button size="sm" name="act" value="yes" disabled={busy}>Join</Button><Button size="sm" variant="outline" name="act" value="no" formNoValidate disabled={busy}>Say no</Button>
      {said.error && <p role="alert" className="w-full font-medium text-bad">{said.error}</p>}
    </form>
  );
}
