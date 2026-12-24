import Link from "next/link";
import { CircleAlert, GitCompare, ListChecks, ShieldCheck, TriangleAlert } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { login } from "../actions";

const POINTS = [
  { icon: GitCompare, text: "Match your purchase books with the GST portal statement." },
  { icon: TriangleAlert, text: "See why each invoice differs and what credit is at risk." },
  { icon: ShieldCheck, text: "A person decides every call. Nothing is filed from this tool." },
];

export default async function Login({ searchParams }: { searchParams: Promise<{ error?: string }> }) {
  const { error } = await searchParams;
  return (
    <main className="grid min-h-screen bg-background md:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
      <section className="flex flex-col justify-between border-b px-8 py-10 md:border-r md:border-b-0 md:px-16 md:py-14">
        <div className="flex items-center gap-2.5">
          <span className="grid size-8 place-items-center rounded-[3px] bg-foreground text-background"><ListChecks className="size-4" /></span>
          <span className="text-sm font-semibold">ITC Reconciliation</span>
        </div>
        <div className="my-14 max-w-xl">
          <h1 className="text-5xl md:text-6xl" style={{ letterSpacing: "-0.035em", lineHeight: 1.02 }}>Every invoice, matched and explained.</h1>
          <ul className="mt-10 space-y-4 border-t pt-6">
            {POINTS.map((p) => (
              <li key={p.text} className="flex items-start gap-3 text-sm text-muted-foreground"><p.icon className="mt-0.5 size-4 shrink-0 text-brand" aria-hidden />{p.text}</li>
            ))}
          </ul>
        </div>
        <p className="hidden text-xs text-muted-foreground md:block">Input tax credit reconciliation for GST returns.</p>
      </section>
      <section className="grid place-items-center px-8 py-12">
        <div className="w-full max-w-sm">
          <h2 className="!mt-0 text-2xl" style={{ letterSpacing: "-0.02em" }}>Sign in</h2>
          <p className="mt-1 text-sm text-muted-foreground">New here? <Link href="/signup">Create an account for your business</Link>.</p>
          <form action={login} className="mt-8 grid gap-5">
            <div className="grid gap-1.5"><Label htmlFor="email">Email</Label><Input id="email" name="email" type="email" required autoComplete="username" autoFocus className="h-10" /></div>
            <div className="grid gap-1.5"><Label htmlFor="password">Password</Label><Input id="password" name="password" type="password" required autoComplete="current-password" className="h-10" /></div>
            {error && <p role="alert" className="flex items-center gap-2 text-sm font-medium text-bad"><CircleAlert className="size-4" aria-hidden />Wrong email or password.</p>}
            <Button type="submit" className="h-10 w-full">Sign in</Button>
          </form>
        </div>
      </section>
    </main>
  );
}
