import { cn } from "@/lib/utils";

export type Seg = { label: string; n: number; cls: string };

// One bar split into parts. Every part is also named with its count in the legend, so colour is never the only signal.
export function StackBar({ segs }: { segs: Seg[] }) {
  const total = segs.reduce((a, s) => a + s.n, 0);
  if (total === 0) return null;
  return (
    <div>
      <div role="img" aria-label={segs.map((s) => `${s.label} ${s.n}`).join(", ")} className="flex h-2.5 w-full gap-px overflow-hidden rounded-[2px] bg-border">
        {segs.filter((s) => s.n > 0).map((s) => <div key={s.label} className={s.cls} style={{ width: `${(s.n / total) * 100}%` }} />)}
      </div>
      <ul className="mt-3 flex flex-wrap gap-x-6 gap-y-1 text-sm">
        {segs.map((s) => (
          <li key={s.label} className="flex items-center gap-2">
            <span className={cn("size-2 rounded-full", s.cls)} aria-hidden />
            <span className="text-muted-foreground">{s.label}</span>
            <span className="font-medium tabular-nums">{s.n}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

// Books against portal, one pair of bars per period, on one shared scale.
export function PeriodBars({ rows }: { rows: { label: string; books: number; portal: number }[] }) {
  const max = Math.max(1, ...rows.flatMap((r) => [r.books, r.portal]));
  return (
    <div>
      <ul className="space-y-3">
        {rows.map((r) => (
          <li key={r.label} className="grid grid-cols-[72px_1fr] items-center gap-3 text-sm">
            <span className="text-muted-foreground">{r.label}</span>
            <div className="space-y-1">
              {([["Books", r.books, "bg-foreground"], ["Portal", r.portal, "bg-brand"]] as const).map(([k, n, c]) => (
                <div key={k} className="flex items-center gap-2">
                  <div className={cn("h-2 rounded-[2px]", c)} style={{ width: `${(n / max) * 100}%` }} />
                  <span className="text-xs tabular-nums text-muted-foreground">{k} {n}</span>
                </div>
              ))}
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}

// Donut: `value` of `total`, centre label. The figure is printed too, so the ring is never the only signal.
export function Ring({ value, total, label, size = 148, tone = "text-good" }: { value: number; total: number; label: string; size?: number; tone?: string }) {
  const r = 52, c = 2 * Math.PI * r, f = total > 0 ? Math.min(1, value / total) : 0;
  return (
    <div className="relative shrink-0" style={{ width: size, height: size }} role="img" aria-label={`${label}: ${Math.round(f * 100)}%`}>
      <svg viewBox="0 0 120 120" className="size-full -rotate-90">
        <circle cx="60" cy="60" r={r} fill="none" strokeWidth="9" className="stroke-border" />
        <circle cx="60" cy="60" r={r} fill="none" strokeWidth="9" strokeLinecap="butt" strokeDasharray={`${f * c} ${c}`} className={cn("stroke-current", tone)} />
      </svg>
      <div className="absolute inset-0 grid place-items-center text-center">
        <div><div className="text-3xl font-light tabular-nums" style={{ letterSpacing: "-0.03em" }}>{total > 0 ? Math.round(f * 100) : "–"}<span className="text-base text-muted-foreground">{total > 0 ? "%" : ""}</span></div><div className="text-xs text-muted-foreground">{label}</div></div>
      </div>
    </div>
  );
}

// Labelled horizontal bars on one shared scale.
export function BarList({ rows, fmt = (n: number) => String(n) }: { rows: { label: string; n: number }[]; fmt?: (n: number) => string }) {
  const max = Math.max(1, ...rows.map((r) => r.n));
  return (
    <ul className="space-y-2.5">
      {rows.map((r) => (
        <li key={r.label} className="grid grid-cols-[110px_1fr_auto] items-center gap-3 text-sm">
          <span className="text-muted-foreground">{r.label}</span>
          <div className="h-2 rounded-[2px] bg-border"><div className="h-full rounded-[2px] bg-foreground" style={{ width: `${(r.n / max) * 100}%` }} /></div>
          <span className="tabular-nums">{fmt(r.n)}</span>
        </li>
      ))}
    </ul>
  );
}

// A figure with an icon and a plain label; stands alone, no box.
export function Stat({ icon: Icon, label, value, tone }: { icon: React.ComponentType<{ className?: string }>; label: string; value: React.ReactNode; tone?: string }) {
  return (
    <div>
      <div className="flex items-center gap-1.5 text-sm text-muted-foreground"><Icon className="size-4" />{label}</div>
      <div className={cn("mt-1 text-3xl font-light tabular-nums", tone)} style={{ letterSpacing: "-0.03em" }}>{value}</div>
    </div>
  );
}

// Page title with its icon, used by every page so headings match.
export function PageHead({ icon: Icon, children, lede }: { icon: React.ComponentType<{ className?: string }>; children: React.ReactNode; lede?: React.ReactNode }) {
  return (
    <div>
      <h1 className="flex items-center gap-2.5"><Icon className="size-6 text-brand" />{children}</h1>
      {lede && <p className="lede">{lede}</p>}
    </div>
  );
}
