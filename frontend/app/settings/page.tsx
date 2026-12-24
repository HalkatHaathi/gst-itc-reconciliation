import { can } from "@/lib/roles";
import { Brain, FileText, KeyRound, Power, ScanText, SlidersHorizontal, Zap, type LucideIcon } from "lucide-react";
import { Chip } from "@/components/chip";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/native-select";
import { PageHead, Ring, Stat } from "@/components/viz";
import { api } from "@/lib/api";
import { saveSlot, toggleSlot } from "../actions";

export const dynamic = "force-dynamic";

type Slot = { slot: string; provider: string | null; base_url: string | null; model: string | null; key_set: boolean; capability_ok: boolean; capability_detail: string | null; enabled: boolean; checked_at: string | null };
const WHAT: Record<string, { icon: LucideIcon; name: string; use: string }> = {
  strong: { icon: Brain, name: "Strong model", use: "Second opinions and explanations. Needs structured output." },
  small: { icon: Zap, name: "Small model", use: "Drafts. Needs structured output." },
  vision: { icon: ScanText, name: "Vision model", use: "Reading scanned invoices. Needs image input." },
};

export default async function Settings() {
  const me = await (await api("/api/me")).json();
  const canChange = can(me.role, "approver", "ca");
  const slots: Slot[] = await (await api("/api/model-slots")).json();
  const on = slots.filter((s) => s.enabled).length;
  const failed = slots.filter((s) => s.provider && !s.capability_ok).length;

  return (
    <main className="page">
      <PageHead icon={SlidersHorizontal} lede="Your own models. Text for each slot is sent only to the provider you set here.">Settings</PageHead>

      <div className="flex flex-wrap items-center gap-x-14 gap-y-6 border-b py-8">
        <Ring value={on} total={slots.length} label="slots on" size={128} />
        <Stat icon={FileText} label="Not set up" value={slots.filter((s) => !s.provider).length} />
        <Stat icon={KeyRound} label="Failed check" value={failed} tone={failed ? "text-bad" : undefined} />
      </div>

      <p className="mt-4 max-w-[78ch] text-sm text-muted-foreground">Keys are encrypted and can never be shown again; to change where a key goes, enter it again. Saving runs one test call, and a slot that fails it cannot be turned on.{!canChange && " Only an approver or CA can change these."}</p>

      {slots.map((s) => {
        const w = WHAT[s.slot] ?? { icon: Brain, name: s.slot, use: "" };
        const status = !s.provider ? "Not set up" : !s.capability_ok ? "Check failed" : s.enabled ? "On" : "Off";
        return (
          <section key={s.slot} aria-labelledby={`slot-${s.slot}`} className="grid gap-x-12 gap-y-5 border-b py-8 lg:grid-cols-[320px_minmax(0,1fr)]">
            <div>
              <h2 id={`slot-${s.slot}`} className="!mt-0 flex items-center gap-2"><w.icon className="size-5 text-brand" aria-hidden />{w.name}</h2>
              <p className="text-sm text-muted-foreground">{w.use}</p>
              <div className="mt-3"><Chip tone={status === "On" ? "good" : status === "Check failed" ? "attention" : "plain"}>{status}</Chip></div>
              {s.provider && (
                <dl className="mt-4 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
                  <dt className="text-muted-foreground">Model</dt><dd className="break-all">{s.model}</dd>
                  <dt className="text-muted-foreground">Provider</dt><dd className="break-all">{s.provider}{s.base_url ? ` (${s.base_url})` : ""}</dd>
                  <dt className="text-muted-foreground">Key</dt><dd>{s.key_set ? "Saved" : "Not set"}</dd>
                  <dt className="text-muted-foreground">Check</dt><dd>{s.capability_ok ? "Passed" : "Failed"}{s.capability_detail ? ` (${s.capability_detail})` : ""}</dd>
                </dl>
              )}
            </div>
            {canChange && (
              <div>
                <form action={saveSlot} className="grid gap-4 sm:grid-cols-2">
                  <input type="hidden" name="slot" value={s.slot} />
                  <label>Provider
                    <NativeSelect name="provider" defaultValue={s.provider ?? "openai"}>
                      <option value="anthropic">Anthropic</option><option value="openai">OpenAI</option><option value="openrouter">OpenRouter</option><option value="compatible">Other (OpenAI-compatible)</option>
                    </NativeSelect>
                  </label>
                  <label>Model name<Input name="model" required defaultValue={s.model ?? ""} /></label>
                  <label>Base URL (optional)<Input name="base_url" defaultValue={s.base_url ?? ""} /></label>
                  <label>API key<Input name="api_key" type="password" autoComplete="off" placeholder={s.key_set ? "Leave empty to keep the saved key" : ""} /></label>
                  <Button className="sm:col-span-2 sm:justify-self-start">Save and test</Button>
                </form>
                {s.provider && (
                  <form action={toggleSlot} className="mt-3">
                    <input type="hidden" name="slot" value={s.slot} /><input type="hidden" name="action" value={s.enabled ? "disable" : "enable"} />
                    <Button variant="outline" disabled={!s.enabled && !s.capability_ok}><Power />{s.enabled ? "Turn off" : "Turn on"}</Button>
                  </form>
                )}
              </div>
            )}
          </section>
        );
      })}
    </main>
  );
}
