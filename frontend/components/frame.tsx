"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect } from "react";
import { BookOpen, ClipboardList, FileText, LayoutGrid, ListChecks, LogOut, ShieldCheck, SlidersHorizontal, Upload, Users } from "lucide-react";
import { logout } from "@/app/actions";
import { Button } from "@/components/ui/button";
import { ROLE } from "@/lib/roles";
import { cn } from "@/lib/utils";

type Me = { email: string; role: string; tenant: string; gstin: string | null; team: number; companies: number; must_change: boolean };
type Item = { href: string; label: string; icon: React.ComponentType<{ className?: string }>; roles?: string[]; team?: boolean };

const GROUPS: { title: string; items: Item[] }[] = [
  { title: "Work", items: [
    { href: "/", label: "Home", icon: LayoutGrid },
    { href: "/intake", label: "Upload bills and 2B", icon: Upload, roles: ["owner", "executive", "approver"] },
    { href: "/notices", label: "Notices", icon: FileText, roles: ["owner", "approver", "ca", "auditor"] },
  ] },
  { title: "Setup", items: [
    { href: "/team", label: "Team", icon: Users },
    { href: "/rules", label: "Rules", icon: BookOpen },
    { href: "/policy", label: "Policy", icon: ShieldCheck, roles: ["owner", "executive", "approver", "ca"], team: true },
    { href: "/settings", label: "Settings", icon: SlidersHorizontal, roles: ["approver", "ca"] },
  ] },
  { title: "Checks", items: [
    { href: "/audit", label: "Audit log", icon: ClipboardList, roles: ["owner", "approver", "ca", "auditor"] },
  ] },
];

// Forms that call a server action directly lose the pressed button's name and value (seen with Next 15.5, React 19 and base-ui buttons),
// so "Approve" arrived as no choice at all. Writing the choice into the form on click makes every such button work.
function usePressedButton() {
  useEffect(() => {
    const pressed = (e: MouseEvent) => {
      const b = (e.target as Element | null)?.closest?.("button[name]") as HTMLButtonElement | null;
      if (!b?.form || b.type !== "submit") return;
      let h = b.form.querySelector<HTMLInputElement>(`input[data-pressed="${CSS.escape(b.name)}"]`);
      if (!h) {
        h = Object.assign(document.createElement("input"), { type: "hidden", name: b.name });
        h.dataset.pressed = b.name;
        b.form.prepend(h);
      }
      h.value = b.value;
    };
    document.addEventListener("click", pressed, true);
    return () => document.removeEventListener("click", pressed, true);
  }, []);
}

export function Frame({ me, children }: { me: Me | null; children: React.ReactNode }) {
  usePressedButton();
  const path = usePathname();
  if (!me || path.startsWith("/login") || path.startsWith("/signup") || me.must_change) return <>{children}</>;
  const active = (href: string) => (href === "/" ? path === "/" || path.startsWith("/months") : path.startsWith(href));
  return (
    <div className="grid min-h-screen grid-cols-1 md:grid-cols-[224px_minmax(0,1fr)]">
      <a href="#main" className="skip-link">Skip to content</a>
      <aside className="flex flex-col border-b bg-sidebar md:sticky md:top-0 md:h-screen md:border-r md:border-b-0">
        <div className="flex items-center gap-2.5 px-4 py-3.5">
          <span className="grid size-7 place-items-center rounded-[3px] bg-foreground text-background"><ListChecks className="size-4" /></span>
          <div className="leading-tight">
            <div className="text-sm font-semibold">ITC Reconciliation</div>
            <div className="text-xs text-muted-foreground">{me.tenant}</div>
          </div>
        </div>
        <nav aria-label="Main" className="flex flex-1 gap-4 overflow-x-auto px-2 pb-3 md:flex-col md:gap-5 md:overflow-y-auto md:pt-1">
          {GROUPS.map((g) => ({ ...g, items: g.items.filter((i) => (!i.roles || i.roles.includes(me.role)) && (!i.team || me.team > 1)) })).filter((g) => g.items.length).map((g) => (
            <div key={g.title} className="flex gap-0.5 md:flex-col">
              <div className="hidden px-2.5 pb-1 text-xs font-medium text-muted-foreground md:block">{g.title}</div>
              {g.items.map((i) => {
                const on = active(i.href);
                return (
                  <Link
                    key={i.href}
                    href={i.href}
                    aria-current={on ? "page" : undefined}
                    className={cn(
                      "flex items-center gap-2.5 rounded-[3px] px-2.5 py-1.5 text-sm whitespace-nowrap text-foreground no-underline transition-colors hover:bg-sidebar-accent hover:no-underline",
                      on && "bg-sidebar-accent font-medium",
                    )}
                  >
                    <i.icon className={cn("size-4 text-muted-foreground", on && "text-brand")} />
                    {i.label}
                  </Link>
                );
              })}
            </div>
          ))}
        </nav>
        <div className="hidden px-4 py-3 text-xs text-muted-foreground md:block">
          <p>Recommends and prepares. A person decides. Nothing is filed or sent.</p>
        </div>
      </aside>
      <div className="min-w-0">
        <header className="flex h-12 items-center justify-between gap-4 border-b px-4 md:px-8">
          <div className="flex items-center gap-2 text-sm">
            <span className="hidden font-medium md:inline">{me.tenant}</span>
            {me.companies > 1 && <><span className="hidden font-mono text-xs text-muted-foreground lg:inline">{me.gstin}</span><Link href="/#numbers">Switch</Link></>}
          </div>
          <div className="flex items-center gap-3 text-sm">
            <Link href="/team" className="hidden text-muted-foreground md:inline">{me.email}</Link>
            <span className="text-sm font-medium">{ROLE[me.role] ?? me.role}</span>
            <form action={logout}><Button variant="ghost" size="sm"><LogOut />Sign out</Button></form>
          </div>
        </header>
        <div id="main" tabIndex={-1} className="outline-none">{children}</div>
      </div>
    </div>
  );
}
