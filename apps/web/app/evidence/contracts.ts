import { z } from "zod";

export const modes = ["deterministic", "learned", "combined"] as const;
const id = z.string().regex(/^[a-f0-9]{24}$/);
const hash = z.string().regex(/^[a-f0-9]{64}$/);
const n = z.number(),
  text = z.string(),
  refs = z.array(id).max(96),
  strings = z.array(text);
const span = z.object({
  at: n,
  ms: n.nonnegative(),
  ref: id,
  trace: id,
  service: text,
  operation: text,
  parent: id.nullable(),
  received: n,
  seen: n,
  metrics: z.record(text, n),
});
const interval = z.object({ start: n, end: n });
const receipt = z.object({
  slot: z.enum(["task", "scheduled", "ingress"]),
  producer: n,
  consumer: n,
  lost: n,
  cpu_pct: n,
  resource: id,
  waits_for: id.nullable(),
  holder: id.nullable(),
  barrier: id.nullable(),
  committed: id.nullable(),
  join: z.enum(["all", "serial"]),
  wait: interval.nullable(),
  lease: interval.nullable(),
  query: interval.nullable(),
  flush: interval.nullable(),
  attempts: z
    .array(
      z.object({
        lookup: interval,
        backoff: interval.nullable(),
        number: n,
        result: z.enum(["temporary", "ok"]),
      }),
    )
    .max(2),
});
const capture = z.object({
  source: z.literal("checkout-b1"),
  window: z.object({
    start: n,
    onset: n,
    cutoff: n,
    records: z.array(span).min(1).max(96),
  }),
  receipts: z.record(id, receipt),
  ends: z.record(text, n),
});
const phase = z.enum(["query", "journal", "holder", "retry", "resolver"]);
const prop = z.object({ mechanism: phase, episode: id, refs: refs.min(1) });
const binding = z.object({
  witnesses: refs,
  support: refs,
  contrary: refs,
  missing: strings,
});
const pair = z.tuple([n, n]);
const report = z.object({
  snapshot: hash,
  complete: z.boolean(),
  contradictions: refs,
  proposals: z.array(prop),
  features: z
    .array(
      z.object({
        task: id,
        ingress: id,
        operation: text,
        baseline: refs,
        normal_ms: n,
        elapsed_ms: n,
        measured_ms: n,
        overlap_ms: n,
        exclusive_ms: n,
        unknown_ms: n,
        symptom: z.boolean(),
        excess: z.record(text, n),
      }),
    )
    .min(1),
  episodes: z.array(
    z.object({
      key: id,
      members: refs.min(1),
      operation: text,
      onset: pair,
      recovery: pair.nullable(),
      relation: text,
    }),
  ),
  accepted: z.array(
    z.object({
      episode: id,
      mechanism: phase,
      operation: text,
      evidence: binding,
    }),
  ),
  unresolved: z.array(z.object({ proposal: prop, evidence: binding })),
  abstention: z
    .object({
      codes: strings.min(1),
      residual: refs,
      next_measurement: strings.min(1),
    })
    .nullable(),
});
const mode = z.enum(modes);
const replay = z.object({
  capture,
  mode,
  report,
  rules: z.array(prop),
  experimental: z.array(prop),
  legacy: z.array(z.tuple([text, text])),
});
export type Run = z.infer<typeof replay>;
export type Receipt = z.infer<typeof receipt>;
export type Proposal = z.infer<typeof prop>;
const nano = text.regex(/^\d{1,20}$/);
const token = z.object({ service: text, operation: text, kind: n });
const facts = z.object({
  spans: z
    .array(
      token.extend({
        trace: id,
        ref: id,
        parent: id.nullable(),
        links: z.array(id),
        start_ns: nano,
        end_ns: nano,
        status: n,
        events_ns: z.array(nano),
      }),
    )
    .min(1)
    .max(1024),
  notices: strings,
});
const timing = z.object({
  waterfall: z.array(
    z.object({
      ref: id,
      offset_ns: nano,
      duration_ns: nano,
      child_union_ns: nano,
    }),
  ),
  operations: z.array(
    token.extend({ count: n, min_ns: nano, median_low_ns: nano, max_ns: nano }),
  ),
  dependencies: z.array(z.tuple([id, id])),
});
const common = z.object({
  version: z.literal("traceweld-bundle-1"),
  source: z.object({
    origin: z.enum(["instrumented-demo", "synthetic", "user"]),
    adapter: z.enum(["otlp-json-1", "checkout-b1-1", "checkout-bridge-1"]),
    sha256: hash,
    sidecar_sha256: hash.nullable(),
  }),
  content_sha256: hash,
  quality: strings,
});
const observed = common.extend({
  level: z.literal("observation"),
  timing,
  facts,
  report: z.null(),
  mode: z.null(),
  selection: z.null(),
  disposition: z.literal("descriptive"),
});
const native = common.extend({
  level: z.literal("checkout-b1"),
  timing: z.null(),
  facts: capture,
  report,
  mode,
  selection: z.object({
    rules: z.array(prop),
    filtered_out: z.array(prop),
    upstream_absent: z.array(z.tuple([id, phase])),
  }),
  disposition: z.enum(["accepted", "no-material-symptom", "withheld"]),
});
const envelope = z.object({
  checksum: hash,
  bundle: z.discriminatedUnion("level", [observed, native]),
});
export type Trace = z.infer<typeof observed>;
export type Session =
  | { type: "trace"; trace: Trace; raw: string }
  | {
      type: "checkout";
      index: number | null;
      runs: Run[];
      raw: string[];
      selected: number;
      origin: string;
    };
export const openResponse = z.union([
  z.object({
    version: z.literal("traceweld-open-1"),
    selected: mode.nullable(),
    packets: z.array(text).min(1).max(3),
  }),
  z.object({
    version: z.literal("traceweld-open-1"),
    index: n.int().min(0).max(17),
    selected: mode,
  }),
]);
export const problem = z.object({
  version: z.literal("traceweld-error-1"),
  error: text.max(200),
});
export function ensure(ok: unknown): asserts ok {
  if (!ok) throw new Error("Inconsistent evidence");
}
export function checkRun(run: Run) {
  const { capture: c, report: r } = run;
  const records = new Map(c.window.records.map((s) => [s.ref, s]));
  const episodes = new Map(r.episodes.map((e) => [e.key, e]));
  ensure(
    records.size === c.window.records.length &&
      records.size === Object.keys(c.receipts).length,
  );
  const check = (keys: string[]) =>
    ensure(
      keys.every((k) => records.has(k)) && new Set(keys).size === keys.length,
    );
  for (const s of records.values()) {
    const rc = c.receipts[s.ref];
    ensure(
      rc &&
        (!s.parent || records.has(s.parent)) &&
        (!rc.holder || records.has(rc.holder)) &&
        (!rc.waits_for || records.has(rc.waits_for)),
    );
  }
  for (const f of r.features) {
    check([f.task, f.ingress, ...f.baseline]);
    ensure(records.get(f.task)?.parent === f.ingress);
  }
  for (const e of r.episodes) check(e.members);
  for (const p of [
    ...r.proposals,
    ...run.rules,
    ...run.experimental,
    ...r.unresolved.map((x) => x.proposal),
  ]) {
    check(p.refs);
    ensure(p.refs.every((t) => episodes.get(p.episode)?.members.includes(t)));
  }
  check(r.contradictions);
  check(r.abstention?.residual ?? []);
  ensure(
    r.accepted.length
      ? !r.abstention &&
          r.complete &&
          !r.contradictions.length &&
          !r.unresolved.length
      : r.abstention,
  );
  for (const { evidence: b } of [...r.accepted, ...r.unresolved]) {
    check(b.support);
    check(b.witnesses);
    check(b.contrary);
  }
  for (const p of r.accepted) {
    const e = episodes.get(p.episode),
      b = p.evidence;
    ensure(
      e?.operation === p.operation &&
        !b.missing.length &&
        !b.contrary.length &&
        r.proposals.some(
          (v) => v.episode === p.episode && v.mechanism === p.mechanism,
        ),
    );
    ensure(new Set(b.witnesses.map((t) => records.get(t)?.trace)).size >= 2);
    const expected = new Set<string>();
    const qualified = new Set<string>();
    const refs = e.members.filter((t) => {
      const f = r.features.find((x) => x.task === t);
      if (!f || !(f.excess[p.mechanism] >= 150)) return false;
      ensure(
        f.symptom && f.operation === p.operation && f.baseline.length >= 3,
      );
      expected.add(t).add(f.ingress);
      const holder = c.receipts[t].holder;
      if (holder) expected.add(holder);
      for (const prior of f.baseline) {
        const parent = records.get(prior)?.parent;
        ensure(parent);
        expected.add(prior).add(parent);
      }
      if (
        f.elapsed_ms - f.normal_ms >= 150 &&
        Object.entries(f.excess).every(([k, v]) => k === p.mechanism || v <= 10)
      )
        qualified.add(t);
      return true;
    });
    ensure(
      r.proposals.some(
        (v) =>
          v.episode === p.episode &&
          v.mechanism === p.mechanism &&
          refs.length === v.refs.length &&
          refs.every((t) => v.refs.includes(t)),
      ),
    );
    ensure(
      b.support.length === expected.size &&
        b.support.every((t) => expected.has(t)),
    );
    ensure(
      b.witnesses.length === qualified.size &&
        b.witnesses.every((t) => qualified.has(t)),
    );
    for (const t of b.witnesses) {
      const f = r.features.find((x) => x.task === t);
      ensure(
        e.members.includes(t) &&
          b.support.includes(t) &&
          f?.symptom &&
          f.operation === p.operation &&
          f.excess[p.mechanism] >= 150 &&
          f.baseline.every((ref) => b.support.includes(ref)),
      );
    }
  }
  return run;
}
export function checkModes(runs: Run[]) {
  ensure(
    runs.length === 3 &&
      runs.every(
        (r, i) =>
          r.mode === modes[i] &&
          r.report.snapshot === runs[0].report.snapshot &&
          JSON.stringify(r.capture) === JSON.stringify(runs[0].capture),
      ),
  );
  return runs;
}
export function synthetic(raw: string[], index: number, selected = 0): Session {
  const runs = checkModes(
    raw.map((v) => checkRun(replay.parse(JSON.parse(v)))),
  );
  return {
    type: "checkout",
    runs,
    index,
    raw: raw.map(
      (v) =>
        '{"version":"traceweld-replay-1","index":' +
        index +
        ',"replay":' +
        v +
        "}",
    ),
    selected,
    origin: "Synthetic replay",
  };
}
export function packets(raw: string[], selected: Run["mode"] | null): Session {
  const items = raw.map((s) => envelope.parse(JSON.parse(s)).bundle);
  const first = items[0];
  if (first.level === "observation") {
    ensure(
      items.length === 1 &&
        selected === null &&
        first.source.adapter === "otlp-json-1",
    );
    const ids = new Set(first.facts.spans.map((s) => s.ref));
    ensure(
      ids.size === first.facts.spans.length &&
        first.timing.waterfall.length === ids.size &&
        first.timing.waterfall.every(
          (b, i) => b.ref === first.facts.spans[i].ref,
        ) &&
        first.timing.dependencies.every(([a, b]) => ids.has(a) && ids.has(b)),
    );
    const origins = new Map<string, bigint>();
    const edges = new Set(
      first.timing.dependencies.map(([a, b]) => a + "/" + b),
    );
    let count = 0;
    for (const [i, s] of first.facts.spans.entries()) {
      const start = BigInt(s.start_ns),
        end = BigInt(s.end_ns);
      const bar = first.timing.waterfall[i];
      if (!origins.has(s.trace)) origins.set(s.trace, start);
      ensure(start > 0n && end >= start && end <= 18446744073709551615n);
      ensure(
        BigInt(bar.offset_ns) === start - origins.get(s.trace)! &&
          BigInt(bar.duration_ns) === end - start &&
          BigInt(bar.child_union_ns) <= end - start,
      );
      if (s.parent && ids.has(s.parent)) {
        count++;
        ensure(edges.has(s.parent + "/" + s.ref));
      }
    }
    ensure(count === first.timing.dependencies.length);
    return { type: "trace", trace: first, raw: raw[0] };
  }
  ensure(selected);
  const runs = items.map((b) => {
    ensure(
      b.level === "checkout-b1" &&
        b.source.adapter !== "otlp-json-1" &&
        b.content_sha256 === b.report.snapshot &&
        b.content_sha256 === first.content_sha256 &&
        JSON.stringify(b.source) === JSON.stringify(first.source),
    );
    return checkRun({
      report: b.report,
      mode: b.mode,
      capture: b.facts,
      rules: b.selection.rules,
      experimental: [],
      legacy: [],
    });
  });
  return {
    type: "checkout",
    index: null,
    raw,
    runs: checkModes(runs),
    selected: modes.indexOf(selected),
    origin: first.source.origin,
  };
}
