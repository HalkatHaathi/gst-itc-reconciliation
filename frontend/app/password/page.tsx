import { CircleAlert } from "lucide-react";
import { logout, ownPassword } from "../actions";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

export const metadata = { title: "Choose your password" };

export default async function Password({ searchParams }: { searchParams: Promise<{ error?: string }> }) {
  const { error } = await searchParams;
  return (
    <main className="mx-auto w-full max-w-md px-6 py-12">
      <h1>Choose your own password</h1>
      <p className="mt-2 text-sm text-muted-foreground">If you signed in with a one-time password, change it here first. Only you should know the new one.</p>
      <form action={ownPassword} className="mt-8 grid gap-5">
        <div className="grid gap-1.5"><Label htmlFor="old">Current or one-time password</Label><Input id="old" name="old" type="password" required autoComplete="current-password" className="h-10" /></div>
        <div className="grid gap-1.5"><Label htmlFor="new">New password</Label><Input id="new" name="new" type="password" required minLength={12} autoComplete="new-password" aria-describedby="new-h" className="h-10" /><p id="new-h" className="text-xs text-muted-foreground">At least 12 characters.</p></div>
        {error && <p role="alert" className="flex items-center gap-2 text-sm font-medium text-bad"><CircleAlert className="size-4" aria-hidden />{error}</p>}
        <Button className="h-10 w-full">Save password</Button>
      </form>
      <form action={logout} className="mt-3"><Button variant="ghost" size="sm">Sign out instead</Button></form>
    </main>
  );
}
