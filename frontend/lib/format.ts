// Display helpers. Amounts arrive from the backend as 2-decimal rupee strings; invoice numbers and GSTINs are never touched.
export const inr = (v: string | number | null | undefined) =>
  v === null || v === undefined || v === "" || Number.isNaN(Number(v)) ? "" : Number(v).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
// "2026-11" -> "Nov 2026"
export const periodLabel = (p: string) => {
  const [y, m] = p.split("-");
  return MONTHS[Number(m) - 1] ? `${MONTHS[Number(m) - 1]} ${y}` : p;
};

// GSTR-3B for a period is due on the 20th of the next month.
export function dueDate(p: string): Date {
  const [y, m] = p.split("-").map(Number);
  return new Date(Date.UTC(m === 12 ? y + 1 : y, m === 12 ? 0 : m, 20));
}
export const daysUntil = (d: Date, now = new Date()) =>
  Math.round((d.getTime() - Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate())) / 86_400_000);
export const dueText = (p: string) => {
  const d = dueDate(p), n = daysUntil(d);
  const when = `${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]} ${d.getUTCFullYear()}`;
  if (n < 0) return { text: `Due ${when}, ${-n} day${n === -1 ? "" : "s"} overdue`, tone: "bad" as const };
  if (n === 0) return { text: `Due today (${when})`, tone: "bad" as const };
  return { text: `Due ${when}, ${n} day${n === 1 ? "" : "s"} left`, tone: n <= 7 ? ("warn" as const) : ("plain" as const) };
};

const FIELD: Record<string, string> = { taxable: "Taxable", igst: "IGST", cgst: "CGST", sgst: "SGST" };
// {"igst": "-125.00"} -> ["IGST: portal is ₹125.00 lower"]
export function deltaLines(deltas: Record<string, unknown> | null | undefined): string[] {
  return Object.entries(deltas ?? {}).map(([k, v]) => {
    const n = Number(v);
    const name = FIELD[k] ?? k;
    if (Number.isNaN(n)) return `${name}: ${String(v)}`;
    return `${name}: portal ₹${inr(Math.abs(n))} ${n < 0 ? "lower" : "higher"}`;
  });
}

// "₹1,234.00" / "-₹5.00"; anything non-numeric is shown as it came.
export const rupee = (v: string | number | null | undefined) => {
  if (v === null || v === undefined || v === "") return "";
  const n = Number(v);
  return Number.isNaN(n) ? String(v) : `${n < 0 ? "-" : ""}₹${inr(Math.abs(n))}`;
};
