import type { Proposal, Receipt, Run, Session } from "./contracts";
export const cases = [
  "Reserve latency",
  "Background activity",
  "Parallel operations",
  "Two bursts",
  "Competing delays",
  "Resource contention",
  "Repeated attempts",
  "Lookup latency",
  "Commit latency",
  "Overlapping paths",
  "Serial operations",
  "Later symptom",
  "Producer gap",
  "Partial telemetry",
  "Counter mismatch",
  "Gradual onset",
  "Relapse",
  "Quiet window",
];
export const titles = {
  query: "Query execution",
  holder: "Resource holder",
  resolver: "Resolver lookup",
  retry: "Retry backoff",
  journal: "Journal barrier",
};
export const labels = ["Phase rules", "Learned · experimental", "Combined"];
export const readable = (v: string) => v.toLowerCase().replaceAll("_", " ");
export const ms = (n: number) => Number(n.toFixed(3)) + " ms";
export function state(r: Run["report"]) {
  const c = r.abstention?.codes ?? [];
  return r.accepted.length
    ? "Accepted finding" + (r.accepted.length === 1 ? "" : "s")
    : c.includes("NO_MATERIAL_SYMPTOM")
      ? "No material symptom"
      : c.includes("CONFLICTING_EVIDENCE")
        ? "Conflicting evidence"
        : !r.complete
          ? "Incomplete telemetry"
          : c.includes("AMBIGUOUS_MECHANISM")
            ? "Ambiguous mechanism"
            : "Insufficient evidence";
}
export function compare(base: Run, run: Run) {
  const key = (p: Pick<Proposal, "episode" | "mechanism">) =>
    p.episode + "/" + p.mechanism;
  const original = base.rules.map(key),
    actual = run.report.proposals.map(key);
  const filtered = base.rules.filter((p) => !actual.includes(key(p)));
  const reordered =
    original.filter((k) => actual.includes(k)).join() !== actual.join();
  const changed =
    base.report.accepted.map(key).sort().join() !==
    run.report.accepted.map(key).sort().join();
  const missing = run.report.abstention?.codes.includes("MISSING_PROPOSAL");
  return { filtered, reordered, changed, missing };
}
export type Track = {
  ref: string;
  name: string;
  offset: number;
  duration: number;
  depth: number;
  tone: string;
  exact?: { offset_ns: string; duration_ns: string };
};
export function phases(r: Receipt, ref: string, start: number): Track[] {
  const rows: Track[] = [];
  function add(
    name: string,
    t: { start: number; end: number } | null,
    tone: string,
  ) {
    if (t)
      rows.push({
        name,
        offset: start + t.start,
        duration: t.end - t.start,
        depth: 2,
        ref,
        tone,
      });
  }
  add("Queue wait", r.wait, "wait");
  for (const a of r.attempts) {
    add("Lookup " + a.number, a.lookup, "lookup");
    add("Backoff", a.backoff, "wait");
  }
  add("Query", r.query, "query");
  add("Journal", r.flush, "journal");
  return rows;
}
export function summary(s: Session, mode: number) {
  const version = "traceweld-summary-1";
  if (s.type === "trace") {
    const { content_sha256, quality, timing, source } = s.trace;
    return {
      version,
      snapshot: content_sha256,
      mode: null,
      adapter: source.adapter,
      origin: source.origin,
      quality,
      operations: timing.operations,
      dependencies: timing.dependencies,
      relative_ns: timing.waterfall,
      limit: "Observation only. No mechanism verification.",
    };
  }
  const { report: r, mode: name } = s.runs[mode];
  return {
    version,
    snapshot: r.snapshot,
    index: s.index,
    origin: s.origin,
    mode: name,
    quality: r.abstention?.codes ?? [],
    status: state(r),
    claims: r.accepted,
    contradictions: r.contradictions,
    residual: r.abstention?.residual ?? [],
    operations: r.features.map(
      ({ task, operation, elapsed_ms, normal_ms, baseline }) => ({
        task,
        operation,
        elapsed_ms,
        normal_ms,
        baseline,
      }),
    ),
    limit:
      "Checkout B1 within this capture. Retain full local packet for reproduction.",
  };
}
