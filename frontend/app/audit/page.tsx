import { PageHead } from "@/components/viz";
import { ClipboardList } from "lucide-react";
import Link from "next/link";
import { api } from "@/lib/api";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

export const dynamic = "force-dynamic";

type Event = {
  id: number; at: string; actor_email: string; role: string; action: string;
  object_type: string; object_id: string; before: unknown; after: unknown;
};
const FILTERS = ["actor", "object_type", "object_id", "since", "until"] as const;

export default async function Audit({ searchParams }: { searchParams: Promise<Record<string, string | undefined>> }) {
  const params = await searchParams;
  const query = new URLSearchParams();
  for (const f of FILTERS) if (params[f]) query.set(f, params[f]!);
  const res = await api(`/api/audit?${query}`);

  if (res.status === 403) {
    return <main className="page page-narrow"><PageHead icon={ClipboardList}>Audit log</PageHead><p className="lede">Only an Owner, an Approver, a CA or an Auditor can read the audit log. <Link href="/">Back to home</Link></p></main>;
  }
  const events: Event[] = await res.json();
  const now = new Date(), y = now.getMonth() < 3 ? now.getFullYear() - 1 : now.getFullYear();
  const fy = `${y}-${String((y + 1) % 100).padStart(2, "0")}`;

  return (
    <main className="page">
      <h1>Audit log</h1>
      <p className="lede">Every decision and change, who made it and when. Entries cannot be edited or removed. Newest first, up to 500.</p>
      <p className="mt-3 text-sm">For an audit: <a href={`/year/${fy}`}>download financial year {fy}</a>, each month&apos;s credit at sign-off and now, and every sign-off and reopening. <a href={`/year/${Number(fy.slice(0, 4)) - 1}-${fy.slice(2, 4)}`}>Year before</a>.</p>
      <form className="mt-4 flex flex-wrap items-end gap-3 text-sm">
        {FILTERS.map((f) => (
          <label key={f} className="block capitalize">{f.replace("_", " ")}
            <Input name={f} defaultValue={params[f] ?? ""} placeholder={f === "since" || f === "until" ? "2026-11-01T00:00:00Z" : ""}
              className="mt-1 block rounded border border-border p-1.5" />
          </label>
        ))}
        <Button>Filter</Button>
      </form>
      <Table >
        <TableHeader >
          <TableRow><TableHead>When</TableHead><TableHead>Who</TableHead><TableHead>Role</TableHead><TableHead>Action</TableHead><TableHead>Object</TableHead><TableHead>Before</TableHead><TableHead>After</TableHead></TableRow>
        </TableHeader>
        <TableBody>
          {events.map((e) => (
            <TableRow key={e.id} >
              <TableCell className="whitespace-nowrap">{e.at.replace("T", " ").slice(0, 16)}</TableCell><TableCell>{e.actor_email}</TableCell><TableCell className="text-muted-foreground">{e.role}</TableCell><TableCell>{e.action}</TableCell>
              <TableCell>{e.object_type} {e.object_id}</TableCell>
              <TableCell className="max-w-64"><code className="text-xs break-all">{e.before ? JSON.stringify(e.before) : ""}</code></TableCell>
              <TableCell className="max-w-64"><code className="text-xs break-all">{e.after ? JSON.stringify(e.after) : ""}</code></TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </main>
  );
}
