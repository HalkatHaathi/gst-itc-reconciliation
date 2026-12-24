import Link from "next/link";
import { Users } from "lucide-react";
import { api } from "@/lib/api";
import { PageHead } from "@/components/viz";
import { AddCompany, Team } from "@/components/team";

export const dynamic = "force-dynamic";

export default async function TeamPage() {
  const me = await (await api("/api/me")).json();
  const people = await (await api("/api/team")).json();
  const runs = me.role === "owner" || (me.role === "approver" && !people.some((p: { role: string }) => p.role === "owner"));
  return (
    <main className="page page-narrow">
      <PageHead icon={Users}>Your team</PageHead>
      <p className="lede">People who can open {me.tenant}. Whoever loads or changes a month&apos;s bills cannot sign that month off if someone else here can.{runs ? "" : " The owner adds and removes people."}</p>
      <Team people={people} mine={me.email} runs={runs} />
      <p className="mt-4 text-sm"><Link href="/password">Change your own password</Link></p>
      {me.role === "owner" && (
        <section className="mt-10 border-t pt-6">
          <h2 className="!mt-0">Another GST number</h2>
          <p className="muted text-sm">If your business is registered in more than one state, add each number. Each one keeps its own bills, months and team, and you switch between them with the same sign-in.</p>
          <AddCompany />
        </section>
      )}
    </main>
  );
}
