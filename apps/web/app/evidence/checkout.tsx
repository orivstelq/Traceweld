import { useState } from "react";
import {
  Activity,
  ArrowRight,
  CheckCheck,
  ChevronRight,
  CircleAlert,
  Columns2,
  FileSearch,
  GitBranch,
  Layers3,
} from "lucide-react";
import {
  cases,
  compare,
  labels,
  ms,
  phases,
  readable,
  state,
  titles,
  type Track,
} from "./model";
import type { Run, Session } from "./contracts";
import { Plot, TimeScale, move } from "./plot";
import { Inspector, inspect, Refs } from "./inspector";

function Comparison({
  runs,
  change,
  mode,
}: {
  runs: Run[];
  change: (m: number) => void;
  mode: number;
}) {
  return (
    <div className="compare">
      <h2>
        <Columns2 />
        Same snapshot · three proposers
      </h2>
      {runs.map((x, i) => {
        const { filtered, reordered, changed, missing } = compare(runs[0], x);
        return (
          <section key={i}>
            <button
              className="link"
              onClick={() => change(i)}
              aria-pressed={i === mode}
            >
              {labels[i]} <ArrowRight />
            </button>
            <p>
              {x.report.proposals
                .map(
                  (p) =>
                    "E" +
                    (x.report.episodes.findIndex((e) => e.key === p.episode) +
                      1) +
                    " " +
                    titles[p.mechanism],
                )
                .join(" → ") || "No proposals"}
            </p>
            <p>
              {filtered.length
                ? "Filtered out " +
                  filtered.map((p) => titles[p.mechanism]).join(", ") +
                  ". "
                : ""}
              {reordered
                ? "Order changed. "
                : !filtered.length
                  ? "Original order. "
                  : ""}
              {missing
                ? filtered.length
                  ? "Required proposal missing after filtering. "
                  : "Required proposal absent upstream. "
                : ""}
            </p>
            <b>
              {state(x.report)} ·{" "}
              {changed ? "Decision changed" : "Same decision"}
            </b>
            <p>
              {x.report.accepted
                .map((p) => p.operation + " · " + titles[p.mechanism])
                .join(", ") ||
                x.report.abstention?.codes.map(readable).join(" · ")}
            </p>
          </section>
        );
      })}
      {runs[0].legacy.length > 0 && (
        <p>
          Legacy projection ·{" "}
          {runs[0].legacy.map((row) => row.join(" / ")).join(", ")}
        </p>
      )}
      <p>
        Only candidate selection changes. The verifier rebuilds the same
        measurements and requires two independent witnesses per mechanism. Any
        unresolved issue withholds all findings.
      </p>
    </div>
  );
}

export function Checkout({
  session,
  mode,
  change,
}: {
  session: Extract<Session, { type: "checkout" }>;
  mode: number;
  change: (n: number) => void;
}) {
  const { runs, index } = session;
  const { capture: c, report: r } = runs[mode];
  const { records, start, cutoff, onset } = c.window;
  const by = new Map(records.map((s) => [s.ref, s]));
  const receipt = c.receipts;
  const first =
    r.accepted[0]?.evidence.witnesses[0] ??
    r.contradictions[0] ??
    r.abstention?.residual[0] ??
    r.features.find((x) => x.symptom)?.task ??
    r.features[0].task;
  const [focus, setFocus] = useState(first);
  const [claim, choose] = useState(0);
  const [view, setView] = useState("Trace");
  const [filter, setFilter] = useState("All");
  const selected = by.get(focus)!;
  const rc = receipt[focus];
  const task =
    rc.waits_for ??
    (rc.slot === "scheduled"
      ? records.find((t) => receipt[t.ref].holder === focus)?.ref
      : null) ??
    focus;
  const f = r.features.find((d) => d.task === task);
  const current = r.accepted[claim];
  const evidence = current?.evidence;
  const baseline = [
    ...new Set(
      (current
        ? r.features.filter((x) => evidence?.support.includes(x.task))
        : r.features
      )
        .flatMap((d) => d.baseline)
        .flatMap((t) => [t, by.get(t)!.parent!]),
    ),
  ];
  const residual = r.abstention?.residual ?? [];
  const slow = r.features.filter((d) => d.symptom);
  const peak = [...r.features].sort((a, b) => b.elapsed_ms - a.elapsed_ms)[0];
  const paths = [...new Set(r.features.map((d) => d.operation))];
  const max = Math.max(...records.map((s) => s.ms));
  const window = cutoff - start;
  const rows: Track[] = [];
  const target = by.get(task)!;
  const root = by.get(target.parent ?? task)!;
  const owner = by.get(receipt[task].holder ?? "");
  const zero = Math.min(root.at, owner?.at ?? root.at);
  for (const span of [
    root,
    ...(root === target ? [] : [target]),
    ...(owner ? [owner] : []),
  ]) {
    const rec = receipt[span.ref];
    rows.push({
      ref: span.ref,
      name: span.service + " / " + span.operation,
      offset: span.at - zero,
      duration: span.ms,
      depth: span.parent ? 1 : 0,
      tone: rec.slot,
    });
    if (rec.slot === "task")
      rows.push(...phases(rec, span.ref, span.at - zero));
    if (rec.lease)
      rows.push({
        ref: span.ref,
        name: "Owner lease",
        offset: span.at - zero + rec.lease.start,
        duration: rec.lease.end - rec.lease.start,
        tone: "wait",
        depth: 1,
      });
  }
  const attention = [...new Set([...r.contradictions, ...residual])];
  const classifications = (id: string) =>
    [
      evidence?.witnesses.includes(id) && "Witness",
      baseline.includes(id) && "Baseline",
      evidence?.support.includes(id) && "Support",
      r.contradictions.includes(id) && "Check failed",
      residual.includes(id) && "Residual",
    ]
      .filter(Boolean)
      .join(" · ");
  const scoped = records.filter(
    (s) =>
      filter === "All" ||
      (filter === "Support" && evidence?.support.includes(s.ref)) ||
      (filter === "Attention" && attention.includes(s.ref)) ||
      (filter === "Scheduled" && receipt[s.ref].slot === "scheduled") ||
      (filter === "Baseline" && baseline.includes(s.ref)),
  );
  function select(id: string, show = false) {
    setFocus(id);
    if (!evidence?.support.includes(id)) {
      const related = r.accepted.findIndex((p) =>
        p.evidence.support.includes(id),
      );
      if (related >= 0) choose(related);
    }
    if (show) inspect();
  }
  function finding(i: number) {
    choose(i);
    setFocus(r.accepted[i].evidence.witnesses[0]);
    setView("Trace");
    setFilter("All");
  }
  function jump(id: string) {
    select(id);
    setView("Trace");
  }
  return (
    <>
      <div className="content">
        <div className="heading">
          <div>
            <div className="eyebrow">
              {index === null
                ? session.origin + " · native capture"
                : "Synthetic replay / " +
                  String(index + 1).padStart(2, "0")}{" "}
              · checkout-b1
            </div>
            <h1>{index === null ? "Checkout evidence" : cases[index]}</h1>
            <p className="op">{paths.join(" · ")}</p>
          </div>
          <div
            className={
              "badge " +
              (current ? "accepted" : attention.length ? "alert" : "")
            }
            role="status"
          >
            {current ? <CheckCheck /> : <CircleAlert />}
            {state(r)}
          </div>
        </div>
        <div className="metrics">
          <div>
            <small>Peak ingress</small>
            <strong>{ms(peak.elapsed_ms)}</strong>
          </div>
          <div>
            <small>Matched baseline</small>
            <strong>{ms(peak.normal_ms)}</strong>
          </div>
          <div>
            <small>Slow requests</small>
            <strong>
              {slow.length} <small>/ {r.features.length}</small>
            </strong>
          </div>
          <div title={start + " – " + cutoff + " ms"}>
            <small>Window</small>
            <strong>{window / 1000} s</strong>
          </div>
        </div>
        <div className="next">
          <ArrowRight />
          <span>
            {r.abstention?.next_measurement[0] ??
              "Compare the witness timings with their baseline requests."}
          </span>
          <button
            className="link inspectButton"
            onClick={() => {
              setView("Trace");
              select(first, true);
            }}
          >
            Inspect
            <ChevronRight />
          </button>
        </div>
        <section className="panel overview">
          <div className="panelTitle">
            <Activity />
            <h2>Request timeline</h2>
            <span>Ingress · ms</span>
          </div>
          {paths.map((path) => {
            const points = records.filter(
              (s) =>
                receipt[s.ref].slot === "task" &&
                s.service + " / " + s.operation === path,
            );
            const top = Math.ceil((max * 1.18) / 50) * 50;
            return (
              <div className="series" key={path}>
                {paths.length > 1 && <strong>{path}</strong>}
                <div className="chart">
                  <span className="ymax">{top}</span>
                  <span className="ymid">{top / 2}</span>
                  <span className="ymin">0</span>
                  <div
                    className="before"
                    style={{ width: (100 * (onset - start)) / window + "%" }}
                  >
                    Baseline
                  </div>
                  {points.map((s) => {
                    const d = r.features.find((x) => x.task === s.ref);
                    const latency = by.get(s.parent!)!.ms;
                    const role = classifications(s.ref);
                    return (
                      <button
                        key={s.ref}
                        title={
                          path +
                          " · " +
                          s.at +
                          " ms · " +
                          ms(latency) +
                          " " +
                          role
                        }
                        aria-label={
                          path +
                          " at " +
                          ms(s.at) +
                          " · " +
                          ms(latency) +
                          " " +
                          role
                        }
                        className={
                          (d?.symptom ? "slow " : "") +
                          (evidence?.witnesses.includes(s.ref)
                            ? "witness "
                            : "") +
                          (attention.includes(s.ref)
                            ? "issue"
                            : evidence?.support.includes(s.ref)
                              ? "support"
                              : "")
                        }
                        aria-pressed={task === s.ref}
                        style={{
                          left: (100 * (s.at - start)) / window + "%",
                          width: Math.min(5, 70 / points.length) + "%",
                        }}
                        onClick={() => {
                          setView("Trace");
                          select(s.ref);
                        }}
                      >
                        <span style={{ height: (100 * latency) / top + "%" }}>
                          {(d?.symptom || task === s.ref) && <b>{latency}</b>}
                        </span>
                      </button>
                    );
                  })}
                </div>
                <TimeScale
                  className="scale"
                  labels={[0, 0.25, 0.5, 0.75, 1].map(
                    (x) => Number(((x * window) / 1000).toFixed(3)) + " s",
                  )}
                />
              </div>
            );
          })}
          <div className="legend">
            <span>Observed</span>
            <span>Slow</span>
            {evidence && (
              <>
                <span>Witness</span>
                <span className="support">Support</span>
              </>
            )}
            {!!attention.length && (
              <span className="issue">Failed / residual</span>
            )}
            <span>Selected</span>
          </div>
          {r.episodes.map((e, i) => (
            <button
              key={e.key}
              className="episode"
              onClick={() => jump(e.members[0])}
            >
              <b>
                E{i + 1} · {e.relation}
              </b>
              <span>Onset {e.onset.join("–")} ms</span>
              <span>
                Recovery{" "}
                {e.recovery ? e.recovery.join("–") + " ms" : "unconfirmed"}
              </span>
              <ChevronRight />
            </button>
          ))}
        </section>
        <section className="panel">
          <div className="tabs">
            {["Trace", "Observations", "Compare"].map((t) => (
              <button
                key={t}
                aria-pressed={view === t}
                onClick={() => setView(t)}
              >
                {t === "Trace" ? (
                  <GitBranch />
                ) : t === "Observations" ? (
                  <Layers3 />
                ) : (
                  <Columns2 />
                )}
                {t}
              </button>
            ))}
          </div>
          {view === "Compare" ? (
            <Comparison runs={runs} mode={mode} change={change} />
          ) : view === "Trace" ? (
            <>
              <div className="traceName">
                <div>
                  <b>
                    {target.service} / {target.operation}
                  </b>{" "}
                  <code>{target.trace.slice(0, 10)}</code>
                </div>
                <span>
                  {receipt[task].slot === "task"
                    ? receipt[task].join === "all"
                      ? "Join all · parallel"
                      : "Serial phases"
                    : "Scheduled work"}{" "}
                  · start {zero} ms
                </span>
              </div>
              <Plot
                key={task}
                rows={rows}
                active={focus}
                pick={(id) => select(id, true)}
              />
              {f && (
                <p className="note">
                  Phase union {ms(f.measured_ms)} · overlap removed{" "}
                  {ms(f.overlap_ms)} · unexplained excess {ms(f.unknown_ms)}
                </p>
              )}
            </>
          ) : (
            <>
              <div className="toolbar">
                <label>
                  Show{" "}
                  <select
                    value={filter}
                    onChange={(e) => setFilter(e.target.value)}
                  >
                    {[
                      "All",
                      "Baseline",
                      "Support",
                      "Attention",
                      "Scheduled",
                    ].map((s) => (
                      <option key={s}>{s}</option>
                    ))}
                  </select>
                </label>
                {scoped.length} records
              </div>
              <ol onKeyDown={move}>
                {scoped.map((s) => (
                  <li key={s.ref}>
                    <button
                      className="record"
                      aria-pressed={s.ref === focus}
                      onClick={() => select(s.ref, true)}
                    >
                      <code>{s.ref.slice(0, 8)}</code>
                      <span>
                        {s.service} / {s.operation}
                        <small>{classifications(s.ref)}</small>
                      </span>
                      <span>at {s.at} ms</span>
                      <b>{ms(s.ms)}</b>
                    </button>
                  </li>
                ))}
              </ol>
              {!scoped.length && (
                <p className="note">No matching observations in this window.</p>
              )}
            </>
          )}
        </section>
        <p className="foot">
          Window {start} – {cutoff} ms · {records.length} observations · SHA-256{" "}
          <code>{r.snapshot}</code>
        </p>
      </div>
      <Inspector>
        <div className="section">
          <label className="mode">
            Proposer
            <select value={mode} onChange={(e) => change(+e.target.value)}>
              {labels.map((name, i) => (
                <option key={name} value={i}>
                  {name}
                </option>
              ))}
            </select>
          </label>
          <h2>{current ? "Findings · " + r.accepted.length : state(r)}</h2>
          {r.accepted.map((p, i) => (
            <button
              key={p.mechanism + p.episode}
              aria-pressed={i === claim}
              className="finding"
              onClick={() => finding(i)}
            >
              <span>
                <b>{titles[p.mechanism]}</b>
                <small>
                  E{r.episodes.findIndex((e) => e.key === p.episode) + 1} ·{" "}
                  {p.operation}
                </small>
              </span>
              <ChevronRight />
            </button>
          ))}
          {r.abstention && (
            <>
              <p className="reason">
                {r.abstention.codes.map(readable).join(" · ")}
              </p>
              {r.abstention.next_measurement.map((t) => (
                <p key={t}>{t}</p>
              ))}
              {r.unresolved.map((p) => (
                <p key={p.proposal.mechanism + p.proposal.episode}>
                  Unresolved · {titles[p.proposal.mechanism]} ·{" "}
                  {p.evidence.missing.map(readable).join(", ") ||
                    "global withholding"}
                </p>
              ))}
            </>
          )}
          {evidence && (
            <>
              <Refs
                name="Witnesses"
                ids={evidence.witnesses}
                pick={jump}
                focus={focus}
              />
              <details>
                <summary>{evidence.support.length} supporting records</summary>
                <Refs
                  name="Support"
                  ids={evidence.support.filter((t) => !baseline.includes(t))}
                  pick={jump}
                  focus={focus}
                />
                <Refs
                  name="Baseline"
                  ids={baseline}
                  pick={jump}
                  focus={focus}
                />
              </details>
            </>
          )}
          <Refs
            name="Failed checks"
            ids={r.contradictions}
            pick={jump}
            focus={focus}
          />
          <Refs name="Unexplained" ids={residual} pick={jump} focus={focus} />
        </div>
        <div className="section">
          <h2>
            <FileSearch />
            Selected observation
          </h2>
          <b>
            {selected.service} / {selected.operation}
          </b>
          <p className="role">{classifications(focus) || rc.slot}</p>
          <code>{focus}</code>
          <dl>
            <dt>Start</dt>
            <dd>{ms(selected.at)}</dd>
            <dt>Duration</dt>
            <dd>{ms(selected.ms)}</dd>
            <dt>Received</dt>
            <dd>{ms(selected.received)}</dd>
            <dt>Producer / consumer</dt>
            <dd>
              {rc.producer} / {rc.consumer}
            </dd>
            <dt>CPU</dt>
            <dd>{rc.cpu_pct}%</dd>
          </dl>
          {r.accepted.map(
            (p, i) =>
              p.evidence.support.includes(focus) && (
                <button key={i} className="link" onClick={() => finding(i)}>
                  Finding · {titles[p.mechanism]} <ArrowRight />
                </button>
              ),
          )}
          <div className="refs">
            {(
              [
                ["Caller", selected.parent],
                ["Waited task", rc.waits_for],
                ["Owner", rc.holder],
              ] as const
            ).map(
              ([label, id]) =>
                id &&
                by.has(id) && (
                  <button key={label} onClick={() => jump(id)}>
                    {label} ↗
                  </button>
                ),
            )}
          </div>
          {f && (
            <>
              <h3>Phase excess vs. baseline</h3>
              <dl>
                {Object.entries(f.excess).map(([k, v]) => (
                  <div key={k}>
                    <dt>{titles[k as keyof typeof titles]}</dt>
                    <dd>
                      {v > 0 ? "+" : ""}
                      {ms(v)}
                    </dd>
                  </div>
                ))}
              </dl>
            </>
          )}
          <details>
            <summary>Observation and receipt</summary>
            <pre>
              {JSON.stringify({ selected, receipt: rc, feature: f }, null, 2)}
            </pre>
          </details>
        </div>
      </Inspector>
    </>
  );
}
