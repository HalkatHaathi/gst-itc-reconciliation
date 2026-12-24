import { cn } from "@/lib/utils";

// Status = word in its colour: good green, attention red, open amber, plain grey. The word carries the meaning.
const RULES: [RegExp, Tone][] = [
  [/^(reconciled|approved|accepted?|ready|verified|signed|matched|ok|enabled|on|sent|complete|done|resolved|supported)$/i, "good"],
  [/(mismatch|only[ _]in[ _]books|reject|block|overdue|fail|late|missing|conflict|error|excess|expired|off)/i, "attention"],
  [/(only[ _]on[ _]portal|in[ _]review|pending|draft|proposal|unverified|stale|needs|review|standard rule|provisional|open|simulated|unsigned|could not)/i, "open"],
];
type Tone = "good" | "attention" | "open" | "plain";
export const toneOf = (s: string): Tone => RULES.find(([re]) => re.test(s))?.[1] ?? "plain";

const LOOK: Record<Tone, string> = { good: "text-good", attention: "text-bad", open: "text-warn", plain: "text-muted-foreground" };

export function Chip({ children, tone }: { children: React.ReactNode; tone?: Tone }) {
  const t = tone ?? (typeof children === "string" ? toneOf(children) : "plain");
  return <span className={cn("font-medium", LOOK[t])}>{children}</span>;
}

export const human = (s: string) => s.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
