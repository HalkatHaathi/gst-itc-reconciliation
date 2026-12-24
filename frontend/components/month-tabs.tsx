"use client";
import { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Banknote, BadgeCheck, FileSpreadsheet, GitCompare, Globe, Coins, Inbox, Mail, TriangleAlert, type LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";

const ICON: Record<string, LucideIcon> = { "": TriangleAlert, "/review": GitCompare, "/leakage": Coins, "/eligibility": BadgeCheck, "/eligibility-d": FileSpreadsheet, "/ims": Inbox, "/payments": Banknote, "/rcm-imports": Globe, "/chase": Mail };
// [route, label, whose daily work it is]. Everyone can open every section; the rest sit behind "More" so each role starts with its own.
const TABS: [string, string, string[]][] = [
  ["", "Exceptions", ["owner", "executive", "approver"]], ["/review", "Review pairs", ["owner", "executive", "approver"]],
  ["/chase", "Supplier chase", ["owner", "executive", "approver"]],
  ["/leakage", "Credit at risk", ["approver", "ca"]], ["/eligibility", "Eligibility", ["approver", "ca"]], ["/ims", "IMS", ["approver"]],
  ["/payments", "Payments", ["executive", "ca"]], ["/rcm-imports", "Imports & RCM", ["executive", "ca"]], ["/eligibility-d", "Part D", ["ca"]],
];
const PLAIN: Record<string, string> = { "": "Bills that differ", "/review": "Likely matches", "/chase": "Messages to suppliers" };

// Same look as the shadcn "line" tabs, but each tab is a route.
export function MonthTabs({ id, role, counts = {} }: { id: string; role: string; counts?: Record<string, number> }) {
  const path = usePathname();
  const [all, setAll] = useState(false);
  const shown = TABS.filter(([sub, , roles]) => all || roles.includes(role) || path === `/months/${id}${sub}`);
  return (
    <nav aria-label="Month sections" className="-mb-px flex gap-1 overflow-x-auto">
      {shown.map(([sub, name]) => {
        const label = role === "owner" ? PLAIN[sub] ?? name : name;
        const on = path === `/months/${id}${sub}`;
        return (
          <Link
            key={sub}
            href={`/months/${id}${sub}`}
            aria-current={on ? "page" : undefined}
            className={cn(
              "inline-flex items-center gap-1.5 border-b-2 border-transparent px-3 py-2 text-sm whitespace-nowrap text-muted-foreground no-underline transition-colors hover:text-foreground hover:no-underline",
              on && "border-foreground font-medium text-foreground",
            )}
          >
            {(() => { const I = ICON[sub]; return <I className={cn("size-3.5", on && "text-brand")} aria-hidden />; })()}{label}
            {!!counts[sub] && <span className="ml-1.5 text-xs font-medium tabular-nums text-warn">{counts[sub]}<span className="sr-only"> open</span></span>}
          </Link>
        );
      })}
      {shown.length < TABS.length && <button type="button" onClick={() => setAll(true)} className="cursor-pointer px-3 py-2 text-sm whitespace-nowrap text-muted-foreground hover:text-foreground">More…</button>}
    </nav>
  );
}
