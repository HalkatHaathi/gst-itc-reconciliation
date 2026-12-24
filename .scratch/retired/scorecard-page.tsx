import Link from "next/link";
import { api } from "@/lib/api";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

export const dynamic = "force-dynamic";

type Cls = { precision: number | null; recall: number | null; support: number; predicted: number };
type Report = { n: number; accuracy: number; classes: Record<string, Cls>; confusion: Record<string, Record<string, number>> };
type Card = {
  label: string; note: string; train_seeds: number[]; heldout_seeds: number[]; invoices_per_world: number;
  train_exceptions: number; heldout_exceptions: number; classes_without_examples: number; baselines: Record<string, Report>;
};

const NAME: Record<string, string> = { rules: "Rules only", tfidf_logreg: "TF-IDF + logistic regression" };
type Sys = { accuracy: number | null; n: number; latency_ms_per_1000: number; cost_usd_per_1000: number; state?: string; reason?: string; queues?: Record<string, number>; proposal_coverage?: number | null; proposal_precision?: number | null; note?: string };
type Split = { n: number; systems: Record<string, Sys> };
type Cal = { model_version: string; high: number; low: number; proposals_enabled: boolean; ece_raw: number; ece_calibrated: number; target_precision: number;
  reliability: { lo: number; hi: number; n: number; confidence: number; accuracy: number }[]; coverage_curve: { coverage: number; accuracy: number; threshold: number }[] };
type Cycle = { label: string; note: string; heldout: Split; shifted: Split; calibration: { cause: Cal }; classes_scored: number; classes_total: number;
  manual_baseline: { minutes_per_exception: number; state: string; source: string } };
const SYS: Record<string, string> = { rules: "Rules", tfidf_logreg: "TF-IDF + logistic regression", system1: "System 1 (Jev)", router: "Router" };
const pct = (x: number | null) => (x === null ? "n/a" : `${(x * 100).toFixed(1)}%`);

export default async function Scorecard() {
  const card: Card = await (await api("/api/scorecard")).json();
  const c1: Cycle = await (await api("/api/scorecard/cycle1")).json();
  const cal = c1.calibration.cause;
  const llm: { model_version: string; note: string; heldout: Sys & { unusable: number; tokens_in: number }; shifted: Sys & { unusable: number; tokens_in: number } } | null = await (await api("/api/scorecard/llm-only")).json();
  return (
    <main className="page">
      <h1>Cycle 1 scorecard</h1>
      <Alert className="mt-3"><AlertDescription>{c1.label}</AlertDescription></Alert>
      <p className="mt-3 text-sm">{c1.note}</p>
      {(["heldout", "shifted"] as const).map((k) => (
        <section key={k} className="mt-8">
          <h2>{k === "heldout" ? "Held-out seeds" : "Shifted set (hand-written, different formats)"}: {c1[k].n} exceptions</h2>
          <Table >
            <TableHeader ><TableRow><TableHead>System</TableHead><TableHead className="text-right">Accuracy</TableHead><TableHead className="text-right">Offered as proposal</TableHead><TableHead className="text-right">ms per 1,000</TableHead><TableHead className="text-right">USD per 1,000</TableHead></TableRow></TableHeader>
            <TableBody>
              {Object.entries(c1[k].systems).map(([name, v]) => (
                <TableRow key={name} ><TableCell>{SYS[name]}</TableCell>
                  {v.state ? <TableCell colSpan={4} className="text-right text-muted-foreground">{v.state}: {v.reason}</TableCell> : <>
                    <TableCell className="text-right">{pct(v.accuracy)}{name === "router" ? " of proposals" : ""}</TableCell>
                    <TableCell className="text-right">{v.proposal_coverage != null ? pct(v.proposal_coverage) : "all"}</TableCell>
                    <TableCell className="text-right">{v.latency_ms_per_1000.toFixed(1)}</TableCell><TableCell className="text-right">{v.cost_usd_per_1000.toFixed(2)}</TableCell></>}
                </TableRow>
              ))}
            </TableBody>
          </Table>
          <p className="muted mt-2">Router queues: {Object.entries(c1[k].systems.router.queues ?? {}).map(([q, x]) => `${q} ${x}`).join(", ")}. Confusion matrices per system are in the API response.</p>
        </section>
      ))}
      <section className="mt-8">
        <h2>LLM only (your strong model, no System 1)</h2>
        {llm ? (
          <p className="mt-2 text-sm">Model <span className="font-mono text-xs">{llm.model_version}</span>. Held-out sample: {pct(llm.heldout.accuracy)} of {llm.heldout.n} ({llm.heldout.unusable} unusable answers, {llm.heldout.tokens_in} input tokens).
            Shifted set: {pct(llm.shifted.accuracy)} of {llm.shifted.n} ({llm.shifted.unusable} unusable). {llm.note} Compare with the rungs above; cost is priced by your own provider.</p>
        ) : <p className="muted mt-2">Not run for this tenant. It needs an enabled strong model (Settings) and makes one call per case; start it with <span className="font-mono text-xs">POST /api/scorecard/llm-only</span>.</p>}
      </section>
      <section className="mt-8">
        <h2>Calibration of the cause head</h2>
        <p className="mt-2 text-sm">Model version <span className="font-mono text-xs">{cal.model_version}</span>. Expected calibration error on held-out seeds: {pct(cal.ece_raw)} raw, {pct(cal.ece_calibrated)} after isotonic calibration.
          Thresholds from the calibration seeds (target {pct(cal.target_precision)} right): high {cal.high.toFixed(3)}, low {cal.low.toFixed(3)}{cal.proposals_enabled ? "" : "; no confidence reaches the target, so no proposals"}.
          They apply only to this model version; any other version cannot send proposals until recalibrated.</p>
        <div className="mt-4 grid gap-8 md:grid-cols-2">
          <Table className="text-left text-sm"><TableCaption className="mb-1 text-left font-medium">Reliability</TableCaption>
            <TableHeader ><TableRow><TableHead>Confidence bin</TableHead><TableHead className="text-right">Items</TableHead><TableHead className="text-right">Said</TableHead><TableHead className="text-right">Was right</TableHead></TableRow></TableHeader>
            <TableBody>{cal.reliability.map((b) => <TableRow key={b.lo} ><TableCell>{b.lo.toFixed(1)} to {b.hi.toFixed(1)}</TableCell><TableCell className="text-right">{b.n}</TableCell><TableCell className="text-right">{pct(b.confidence)}</TableCell><TableCell className="text-right">{pct(b.accuracy)}</TableCell></TableRow>)}</TableBody></Table>
          <Table className="text-left text-sm"><TableCaption className="mb-1 text-left font-medium">Accuracy versus coverage</TableCaption>
            <TableHeader ><TableRow><TableHead>Most confident share answered</TableHead><TableHead className="text-right">Accuracy</TableHead><TableHead className="text-right">Confidence cut-off</TableHead></TableRow></TableHeader>
            <TableBody>{cal.coverage_curve.map((b) => <TableRow key={b.coverage} ><TableCell>{pct(b.coverage)}</TableCell><TableCell className="text-right">{pct(b.accuracy)}</TableCell><TableCell className="text-right">{b.threshold.toFixed(2)}</TableCell></TableRow>)}</TableBody></Table>
        </div>
        <p className="muted mt-4">Simulated manual comparison: {c1.manual_baseline.minutes_per_exception.toFixed(1)} minutes per exception by hand. {c1.manual_baseline.state}; {c1.manual_baseline.source}.</p>
      </section>
      <h1>Earlier baseline scorecard (demo world, three causes)</h1>
      <Alert className="mt-3"><AlertDescription>{card.label}</AlertDescription></Alert>
      <p className="mt-3 text-sm">{card.note}</p>
      <p className="muted mt-3">
        Trained on {card.train_exceptions} exceptions from seeds {card.train_seeds.join(", ")}; scored on {card.heldout_exceptions} exceptions from
        different seeds {card.heldout_seeds.join(", ")} ({card.invoices_per_world} invoices each). {card.classes_without_examples} of 28 cause classes have no
        examples yet, so nothing is measured for them.
      </p>

      {Object.entries(card.baselines).map(([key, b]) => {
        const labels = [...new Set([...Object.keys(b.confusion), ...Object.values(b.confusion).flatMap((r) => Object.keys(r))])].sort();
        return (
          <section key={key} className="mt-10">
            <h2>{NAME[key] ?? key}: accuracy {pct(b.accuracy)} on {b.n}</h2>
            <Table >
              <TableHeader ><TableRow><TableHead>Cause</TableHead><TableHead className="text-right">Precision</TableHead><TableHead className="text-right">Recall</TableHead><TableHead className="text-right">Examples</TableHead><TableHead className="text-right">Predicted</TableHead></TableRow></TableHeader>
              <TableBody>
                {Object.entries(b.classes).map(([c, v]) => (
                  <TableRow key={c} ><TableCell className="py-2 font-mono text-xs">{c}</TableCell>
                    <TableCell className="text-right">{pct(v.precision)}</TableCell><TableCell className="text-right">{pct(v.recall)}</TableCell><TableCell className="text-right">{v.support}</TableCell><TableCell className="text-right">{v.predicted}</TableCell></TableRow>
                ))}
              </TableBody>
            </Table>
            <h3 className="mt-5 text-sm font-medium">Confusion matrix (rows: planted cause, columns: predicted)</h3>
            <Table className="mt-2 text-left text-sm">
              <TableHeader ><TableRow><TableHead></TableHead>{labels.map((l) => <TableHead key={l} className="px-3 font-mono text-xs">{l}</TableHead>)}</TableRow></TableHeader>
              <TableBody>
                {Object.keys(b.confusion).map((t) => (
                  <TableRow key={t} ><TableCell className="py-2 pr-4 font-mono text-xs">{t}</TableCell>
                    {labels.map((l) => <TableCell key={l} className="px-3 text-right">{b.confusion[t][l] ?? 0}</TableCell>)}</TableRow>
                ))}
              </TableBody>
            </Table>
          </section>
        );
      })}
    </main>
  );
}
