"use client";
import { startTransition, useActionState } from "react";
import { CircleAlert } from "lucide-react";
import { signup } from "@/app/actions";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

export function SignupForm() {
  const [state, action, busy] = useActionState(signup, {});
  const field = (name: string, label: string, props: React.ComponentProps<typeof Input>, hint?: string) => (
    <div className="grid gap-1.5"><Label htmlFor={name}>{label}</Label>
      <Input id={name} name={name} required aria-describedby={hint ? `${name}-h` : undefined} className="h-10" {...props} />
      {hint && <p id={`${name}-h`} className="text-xs text-muted-foreground">{hint}</p>}</div>
  );
  const pick = (name: string, value: string, label: string, first = false) => (
    <label className="flex items-start gap-2 font-normal"><input type="radio" name={name} value={value} required defaultChecked={first} className="mt-1" />{label}</label>
  );
  return (
    // submitted by hand: a form action clears every field when the answer is a refusal
    <form onSubmit={(e) => { e.preventDefault(); const f = new FormData(e.currentTarget); startTransition(() => action(f)); }} className="mt-8 grid gap-5">
      {field("business", "Business name", { autoComplete: "organization", maxLength: 120 })}
      {field("gstin", "GSTIN", { maxLength: 20, autoCapitalize: "characters", spellCheck: false }, "The 15-character number on your GST certificate.")}
      <fieldset className="grid gap-1.5 text-sm"><legend className="mb-1.5 font-medium">How do you pay GST?</legend>
        {pick("registration", "regular", "Regular: I charge GST on my bills and file GSTR-3B", true)}
        {pick("registration", "composition", "Composition scheme: I pay a small fixed percentage (no GST can be claimed back)")}</fieldset>
      <fieldset className="grid gap-1.5 text-sm"><legend className="mb-1.5 font-medium">Do you sell anything that has no GST on it?</legend>
        <p className="text-xs text-muted-foreground">For example fresh vegetables, loose milk or school fees.</p>
        {pick("sells_exempt", "no", "No, everything I sell has GST")}{pick("sells_exempt", "yes", "Yes, some of it")}{pick("sells_exempt", "unsure", "Not sure")}</fieldset>
      {field("email", "Email", { type: "email", autoComplete: "username" })}
      {field("password", "Password", { type: "password", autoComplete: "new-password", minLength: 12 }, "At least 12 characters. It cannot be reset yet, so keep it somewhere safe.")}
      {state.error && <p role="alert" className="flex items-start gap-2 text-sm font-medium text-bad"><CircleAlert className="mt-0.5 size-4 shrink-0" aria-hidden />{state.error}</p>}
      <Button type="submit" disabled={busy} className="h-10 w-full">{busy ? "Creating…" : "Create account"}</Button>
    </form>
  );
}
