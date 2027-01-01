import { useState } from "react";
import { ArrowRight, GitBranch, Info, Layers3 } from "lucide-react";
import { Inspector, inspect, Refs } from "./inspector";
import { Plot } from "./plot";
import { readable } from "./model";
import type { Trace } from "./contracts";

export function LocalEvidence({ trace: b }: { trace: Trace }) {
  const { spans } = b.facts;
  const traces = [...new Set(spans.map((s) => s.trace))];
  const [focus, select] = useState(spans[0].ref);
  const by = new Map(spans.map((s) => [s.ref, s]));
  const active = by.get(focus)!;
  const bars = new Map(b.timing.waterfall.map((v) => [v.ref, v]));
  const visible = spans.filter((s) => s.trace === active.trace);
  const origin = BigInt(visible[0].start_ns);
  const end = visible.reduce(
    (max, s) => (BigInt(s.end_ns) > max ? BigInt(s.end_ns) : max),
    origin,
  );
  const rows = visible.map((s) => {
    const t = bars.get(s.ref)!;
    const seen = new Set([s.ref]);
    let parent = s.parent;
    while (parent && by.has(parent) && !seen.has(parent)) {
      seen.add(parent);
      parent = by.get(parent)!.parent;
    }
    return {
      ref: s.ref,
      name: s.service + " / " + s.operation,
      exact: t,
      offset: Number(t.offset_ns),
      duration: Number(t.duration_ns),
      depth: seen.size - 1,
      tone: s.parent ? "task" : "ingress",
    };
  });
  function pick(id: string) {
    select(id);
    inspect();
  }
  return (
    <>
      <div className="content">
        <div className="heading">
          <div>
            <div className="eyebrow">{b.source.origin} · OTLP JSON</div>
            <h1>Trace observations</h1>
            <p className="op">
              {active.service} / {active.operation}
            </p>
          </div>
          <div className="badge">
            <Info />
            Observation only
          </div>
        </div>
        <div className="metrics observations">
          <div>
            <small>Trace window</small>
            <strong>{String(end - origin)} ns</strong>
          </div>
          <div>
            <small>Spans</small>
            <strong>{visible.length}</strong>
          </div>
          <div>
            <small>Baseline</small>
            <strong>Unavailable</strong>
          </div>
        </div>
        <div className="next">
          <ArrowRight />
          <span>
            Inspect child intervals and parent links. Mechanism verification
            requires a matching checkout capture with receipts.
          </span>
          <button className="link inspectButton" onClick={inspect}>
            Inspect
          </button>
        </div>
        <section className="panel">
          <div className="panelTitle">
            <GitBranch />
            <h2>Spans and dependencies</h2>
          </div>
          <label className="traceName">
            Trace
            <select
              value={active.trace}
              onChange={(e) =>
                select(spans.find((s) => s.trace === e.target.value)!.ref)
              }
            >
              {traces.map((t) => (
                <option key={t}>{t}</option>
              ))}
            </select>
          </label>
          <Plot
            key={active.trace}
            rows={rows}
            active={focus}
            pick={pick}
            unit="ns"
          />
          <p className="note">
            Offsets from {String(origin)} ns Unix time. Exact values in table
            and inspector. Parent links do not prove blocking.
          </p>
        </section>
        <section className="panel">
          <div className="panelTitle">
            <Layers3 />
            <h2>Operations · all traces</h2>
          </div>
          <div className="scroll">
            <table>
              <caption>
                Recorded duration in ns · grouped by service, operation and kind
              </caption>
              <thead>
                <tr>
                  <th>Operation / kind</th>
                  <th>Count</th>
                  <th>Min</th>
                  <th>Lower median</th>
                  <th>Max</th>
                </tr>
              </thead>
              <tbody>
                {b.timing.operations.map((o, i) => (
                  <tr key={i}>
                    <td>
                      {o.service} / {o.operation} · {o.kind}
                    </td>
                    <td>{o.count}</td>
                    <td>{o.min_ns}</td>
                    <td>{o.median_low_ns}</td>
                    <td>{o.max_ns}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
        <p className="foot">
          SHA-256 · <code>{b.content_sha256}</code>
        </p>
      </div>
      <Inspector>
        <div className="section">
          <h2>Capture limits</h2>
          <p>{b.quality.map(readable).join(" · ")}</p>
          <p>
            Trace-only data cannot certify checkout mechanisms or establish
            receipt order.
          </p>
        </div>
        <div className="section">
          <h2>
            {active.service} / {active.operation}
          </h2>
          <code>{focus}</code>
          <dl>
            <dt>Start (Unix ns)</dt>
            <dd>{active.start_ns}</dd>
            <dt>End (Unix ns)</dt>
            <dd>{active.end_ns}</dd>
            <dt>Elapsed</dt>
            <dd>{bars.get(focus)!.duration_ns} ns</dd>
            <dt>Child union</dt>
            <dd>{bars.get(focus)!.child_union_ns} ns</dd>
            <dt>Status</dt>
            <dd>{["Unset", "OK", "Error"][active.status]}</dd>
          </dl>
          <p>
            {active.parent
              ? by.has(active.parent)
                ? "Recorded parent"
                : "Missing parent · " + active.parent
              : "No parent recorded"}
          </p>
          <Refs
            name="Parent"
            ids={active.parent && by.has(active.parent) ? [active.parent] : []}
            pick={select}
            focus={focus}
          />
          <Refs
            name="Children"
            ids={visible.filter((s) => s.parent === focus).map((s) => s.ref)}
            pick={select}
            focus={focus}
          />
          <Refs
            name="Links"
            ids={[...new Set(active.links.filter((k) => by.has(k)))]}
            pick={select}
            focus={focus}
          />
          <details>
            <summary>Span and event timestamps</summary>
            <pre>{JSON.stringify(active, null, 2)}</pre>
          </details>
        </div>
      </Inspector>
    </>
  );
}
