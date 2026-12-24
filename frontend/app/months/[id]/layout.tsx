import Link from "next/link";
import { Download } from "lucide-react";
import { api } from "@/lib/api";
import { Chip, human } from "@/components/chip";
import { buttonVariants } from "@/components/ui/button";
import { MonthTabs } from "@/components/month-tabs";
import { dueText, periodLabel } from "@/lib/format";
import { cn } from "@/lib/utils";

type Month = { id: number; period: string; status: string; books: number; portal: number };

export default async function MonthLayout({ children, params }: { children: React.ReactNode; params: Promise<{ id: string }> }) {
  const { id } = await params;
  const months: Month[] = await (await api("/api/months")).json();
  const me = await (await api("/api/me")).json();
  const m = months.find((x) => String(x.id) === id);
  // Open-work counts for the tabs; a failed lookup just hides the badge.
  const [ex, rq] = await Promise.all([api(`/api/months/${id}/exceptions`), api(`/api/months/${id}/review-queue`)]);
  const open: number = ex.ok ? (await ex.json()).open : 0;
  const pending: number = rq.ok ? (await rq.json()).counts?.pending ?? 0 : 0;
  const due = m ? dueText(m.period) : null;
  return (
    <>
      <div className="border-b px-4 pt-4 md:px-8">
        <div className="mx-auto max-w-[1280px]">
          <nav aria-label="Breadcrumb" className="mb-1 text-xs text-muted-foreground"><Link href="/">Home</Link> / Return period</nav>
          <div className="mb-3 flex flex-wrap items-center gap-x-3 gap-y-1">
            <h1 className="!m-0">{m ? periodLabel(m.period) : `Period #${id}`}</h1>
            {m && <Chip>{human(m.status)}</Chip>}
            {m && <span className="text-sm text-muted-foreground">{m.books} in books · {m.portal} on portal (2B)</span>}
            {due && <span className={cn("text-sm", due.tone === "bad" ? "font-medium text-bad" : due.tone === "warn" ? "font-medium text-warn" : "text-muted-foreground")}>· {due.text}</span>}
            {m && m.portal > 0 && <a href={`/months/${id}/excel`} className={cn(buttonVariants({ variant: "outline", size: "sm" }), "md:ml-auto")}><Download />Download for Excel</a>}
          </div>
          <MonthTabs id={id} role={me.role} counts={{ "": open, "/review": pending }} />
        </div>
      </div>
      {children}
    </>
  );
}
