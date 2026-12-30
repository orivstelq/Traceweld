"use client";
import { useEffect, useState } from "react";
import {
  Activity,
  ArrowRight,
  ChevronRight,
  ShieldCheck,
  ScanLine,
  Download,
  Layers3,
  FileSearch,
  GitBranch,
  TriangleAlert,
} from "lucide-react";
import "./evidence.css";

const cases = [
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
const modes = ["deterministic", "learned", "combined"];
const names: Record<string, string> = {
  query: "Query execution",
  holder: "Scheduled resource holder",
  resolver: "Resolver lookup",
  retry: "Retry backoff",
  journal: "Journal barrier",
};
type Span = {
  ref: string;
  at: number;
  ms: number;
  operation: string;
  service: string;
  trace: string;
  parent: string | null;
  metrics: Record<string, number>;
};
type Receipt = {
  slot: string;
  cpu_pct: number;
  producer: number;
  consumer: number;
  resource: string;
  holder: string | null;
  waits_for: string | null;
  join: string;
};
type Feature = {
  task: string;
  ingress: string;
  operation: string;
  elapsed_ms: number;
  normal_ms: number;
  measured_ms: number;
  overlap_ms: number;
  exclusive_ms: number;
  unknown_ms: number;
  symptom: boolean;
  excess: Record<string, number>;
};
type Proposal = { mechanism: string; episode: string; refs: string[] };
type Episode = {
  key: string;
  operation: string;
  members: string[];
  relation: string;
  onset: number[];
  recovery: number[] | null;
};
type Claim = {
  episode: string;
  mechanism: string;
  operation: string;
  evidence: { witnesses: string[]; support: string[] };
};
type Replay = {
  capture: {
    source: string;
    window: { records: Span[]; onset: number; cutoff: number };
    receipts: Record<string, Receipt>;
  };
  report: {
    snapshot: string;
    features: Feature[];
    episodes: Episode[];
    accepted: Claim[];
    complete: boolean;
    contradictions: string[];
    proposals: Proposal[];
    abstention: {
      codes: string[];
      next_measurement: string[];
      residual: string[];
    } | null;
  };
  legacy: string[][];
  rules: Proposal[];
  experimental: Proposal[];
  mode: string;
};
const ms = (n: number) => Number(n.toFixed(1)) + " ms";
const sec = (n: number) => (n / 1000).toFixed(2) + "s";
const title = (code: string) =>
  code[0] + code.slice(1).toLowerCase().replaceAll("_", " ");
const tabs = ["Trace evidence", "Proposers", "Development"];
function Workspace({ data, index }: { data: Replay; index: number }) {
  const { capture, report: r } = data,
    { records, onset, cutoff } = capture.window,
    spans = Object.fromEntries(records.map((s) => [s.ref, s])),
    receipts = capture.receipts;
  const slow = r.features.filter((x) => x.symptom);
  const [focus, select] = useState(slow[0]?.task ?? r.features[0].task);
  const [tab, setTab] = useState(0);
  const [filter, setFilter] = useState("Follow-up");
  const [claim, pick] = useState(0);
  const selected = spans[focus],
    rc = receipts[focus],
    f = r.features.find((x) => x.task === focus || x.ingress === focus);
  const current = r.accepted[claim];
  const jobs = records.filter((s) => receipts[s.ref].slot === "scheduled");
  const leased = jobs.filter((s) =>
    records.some((t) => receipts[t.ref].holder === s.ref),
  );
  const paths = [...new Set(r.features.map((x) => x.operation))];
  const max = Math.max(...records.map((s) => s.ms));
  const rows = records.filter(
    (s) =>
      filter === "All" ||
      (filter === "Support"
        ? current?.evidence.support.includes(s.ref)
        : filter === "Scheduled"
          ? receipts[s.ref].slot === "scheduled"
          : filter === "Attention"
            ? [...r.contradictions, ...(r.abstention?.residual ?? [])].includes(
                s.ref,
              )
            : s.at >= onset && !!s.parent),
  );
  function inspect(id: string, group = "All") {
    select(id);
    setFilter(group);
    setTab(0);
  }
  function jump(id: string) {
    inspect(id);
    document.getElementById("observed")?.scrollIntoView({ block: "nearest" });
  }
  function seq(values: Proposal[]) {
    return values.map((p) => names[p.mechanism]).join(" → ") || "No proposals";
  }
  function elapsed(values: number[] | null) {
    return values ? values.map(sec).join(" – ") : "Unconfirmed";
  }
  return (
    <>
      <div className="evIntro">
        <div>
          <div className="evKicker">
            CHECKOUT &nbsp; / &nbsp; CAPTURE{" "}
            {String(index + 1).padStart(2, "0")}
          </div>
          <h1>{cases[index]}</h1>
          <p>
            {slow.length} slow requests · {paths.length}{" "}
            {paths.length === 1 ? "path" : "paths"} · {records.length}{" "}
            observations · {sec(cutoff)} window
          </p>
        </div>
        <div className="evSummary">
          <span className={r.accepted.length ? "evGood" : "evWarn"}>
            {r.accepted.length ? (
              <ShieldCheck size={17} />
            ) : (
              <TriangleAlert size={17} />
            )}{" "}
            {r.accepted.length ? r.accepted.length + " supported" : "Abstained"}
          </span>
          <span>
            {r.episodes.length}{" "}
            {r.episodes.length === 1 ? "episode" : "episodes"}
          </span>
          <span>{r.complete ? "Stream intact" : "Evidence gaps"}</span>
        </div>
      </div>
      <div className="evLayout">
        <div className="evPanel">
          <div className="evRow">
            <h2>
              <Activity />
              Request timeline
            </h2>
            <small>Ingress duration · ms</small>
          </div>
          <div className="evPlot">
            {paths.map((path) => {
              const samples = r.features.filter((d) => d.operation === path);
              const before = records.filter(
                (s) => s.at < onset && s.service + " / " + s.operation === path,
              );
              const points = [
                ...before.map((s) => ({
                  task: s.ref,
                  elapsed_ms: spans[s.parent!].ms,
                  symptom: false,
                })),
                ...samples,
              ];
              return (
                <div key={path}>
                  <div className="evRow">
                    <strong>{path}</strong>
                    <small>Median before · {ms(samples[0].normal_ms)}</small>
                  </div>
                  <div
                    className="evChart"
                    style={{ borderColor: "var(--tw-color-line)" }}
                  >
                    <div
                      className="evBefore"
                      style={{ width: (100 * onset) / cutoff + "%" }}
                    >
                      Baseline
                    </div>
                    {r.episodes
                      .filter((e) => e.operation === path)
                      .map((e) => (
                        <div
                          className="evRange"
                          key={e.key}
                          style={{
                            left: (100 * spans[e.members[0]].at) / cutoff + "%",
                            width:
                              (100 *
                                (spans[e.members.at(-1)!].at -
                                  spans[e.members[0]].at)) /
                                cutoff +
                              4 +
                              "%",
                          }}
                        />
                      ))}
                    {points.map((x, i) => (
                      <button
                        key={x.task}
                        className={"evPoint " + (x.symptom ? "slow" : "")}
                        aria-pressed={x.task === focus}
                        aria-label={
                          path +
                          " request " +
                          (i + 1) +
                          " · " +
                          ms(x.elapsed_ms)
                        }
                        style={{
                          left: (100 * spans[x.task].at) / cutoff + "%",
                          height: Math.max(11, (x.elapsed_ms / max) * 82) + "%",
                        }}
                        title={ms(x.elapsed_ms)}
                        onClick={() =>
                          inspect(
                            x.task,
                            i < before.length ? "All" : "Follow-up",
                          )
                        }
                      >
                        <b>{x.elapsed_ms}</b>
                      </button>
                    ))}
                  </div>
                </div>
              );
            })}
            <div className="evScale">
              {[0, 1, 2, 3, 4].map((i) => (
                <span key={i}>{sec((cutoff * i) / 4)}</span>
              ))}
            </div>
          </div>
          <div className="evLegend">
            <i /> Observed <i /> Slow <i /> Inferred episode
          </div>
          {jobs.length > 0 && (
            <button
              className="evEpisode"
              onClick={() => inspect(jobs[0].ref, "Scheduled")}
            >
              <strong>Scheduled work</strong>
              <span>
                {jobs.length} tasks · {leased.length} linked to a waiting
                request
              </span>
              <ChevronRight size={14} />
            </button>
          )}
          {r.episodes.map((e, i) => (
            <button
              className="evEpisode"
              key={e.key}
              onClick={() => inspect(e.members[0], "Follow-up")}
            >
              <strong>
                E{i + 1} · {e.relation}
              </strong>
              <span>Onset {elapsed(e.onset)}</span>
              <span>Recovery {elapsed(e.recovery)}</span>
              <ChevronRight size={14} />
            </button>
          ))}
        </div>
        <div className="evPanel evFind">
          <div className="evRow">
            <h2>
              <ShieldCheck />
              Verification
            </h2>
            <small>Contract B1</small>
          </div>
          {r.accepted.map((x, i) => (
            <button
              key={x.episode + x.mechanism}
              aria-pressed={i === claim}
              onClick={() => {
                pick(i);
                inspect(x.evidence.witnesses[0], "Support");
              }}
            >
              <span>
                <strong>{names[x.mechanism]}</strong>
                <small>
                  E{r.episodes.findIndex((e) => e.key === x.episode) + 1} ·{" "}
                  {x.operation}
                </small>
              </span>
              <span>
                {x.evidence.witnesses.length} witnesses{" "}
                <ChevronRight size={14} />
              </span>
            </button>
          ))}
          {current && (
            <div className="evExplain">
              <p>
                Repeated ingress impact with other phases near baseline.{" "}
                {current.evidence.support.length} supporting records, including
                matched comparisons.
              </p>
              <div className="evRefs">
                {current.evidence.witnesses.map((t) => (
                  <button key={t} onClick={() => inspect(t, "Support")}>
                    {t.slice(0, 8)} ↗
                  </button>
                ))}
              </div>
            </div>
          )}
          {r.abstention && (
            <div className="evExplain">
              <strong className="evWarn">
                {r.abstention.codes.map(title).join(" · ")}
              </strong>
              {r.abstention.next_measurement.map((v) => (
                <p key={v}>{v}</p>
              ))}
              {r.proposals.length > 0 && <p>Unresolved · {seq(r.proposals)}</p>}
              {r.abstention.residual.length > 0 && (
                <button
                  className="btn"
                  onClick={() =>
                    inspect(r.abstention!.residual[0], "Attention")
                  }
                >
                  {r.abstention.residual.length} unexplained{" "}
                  <ArrowRight size={14} />
                </button>
              )}
            </div>
          )}
        </div>
      </div>
      <div className="evTabs">
        {tabs.map((t, i) => (
          <button key={t} aria-pressed={tab === i} onClick={() => setTab(i)}>
            {t}
          </button>
        ))}
      </div>
      {tab === 0 ? (
        <div className="evLayout" id="observed">
          <div className="evPanel">
            <div className="evRow">
              <h2>
                <Layers3 />
                Observations
              </h2>
              <select
                value={filter}
                aria-label="Observation filter"
                onChange={(e) => setFilter(e.target.value)}
              >
                {["Follow-up", "All", "Support", "Scheduled", "Attention"].map(
                  (t) => (
                    <option key={t}>{t}</option>
                  ),
                )}
              </select>
            </div>
            <div className="evList" key={filter + focus}>
              <div className="evCols">
                <span>Time</span>
                <span>Span</span>
                <span>Elapsed</span>
                <span>CPU</span>
                <span>Reference</span>
              </div>
              {rows.map((s) => (
                <button
                  key={s.ref}
                  className="evCols"
                  aria-pressed={focus === s.ref}
                  ref={(el) => {
                    if (el && focus === s.ref && el.parentElement)
                      el.parentElement.scrollTop = Math.max(
                        0,
                        el.offsetTop - 100,
                      );
                  }}
                  onClick={() => select(s.ref)}
                >
                  <span>{sec(s.at)}</span>
                  <span>
                    {s.service} / {s.operation}
                  </span>
                  <span
                    className="evBar"
                    style={{ backgroundSize: (100 * s.ms) / max + "% 100%" }}
                  >
                    {ms(s.ms)}
                  </span>
                  <span>{receipts[s.ref].cpu_pct}%</span>
                  <code>{s.ref.slice(0, 8)}</code>
                </button>
              ))}
              {!rows.length && (
                <p className="evExplain">No matching records in this window.</p>
              )}
            </div>
          </div>
          <div className="evPanel evInspect">
            <div className="evRow">
              <h2>
                <FileSearch />
                Evidence inspector
              </h2>
              <small>{rc.slot}</small>
            </div>
            <div className="evExplain">
              <strong>
                {selected.service} / {selected.operation}
              </strong>
              <code>{focus}</code>
              <p>Trace · {selected.trace}</p>
              <p>Resource · {rc.resource}</p>
              {r.contradictions.includes(focus) && (
                <strong className="evWarn">
                  Evidence check failed for this observation
                </strong>
              )}
              <dl>
                <dt>Observed duration</dt>
                <dd>{ms(selected.ms)}</dd>
                <dt>Producer / consumer</dt>
                <dd>
                  {rc.producer} / {rc.consumer}
                </dd>
              </dl>
              <div className="evRefs">
                {selected.parent && (
                  <button onClick={() => jump(selected.parent!)}>
                    Caller ↗
                  </button>
                )}
                {rc.waits_for && (
                  <button onClick={() => jump(rc.waits_for!)}>Task ↗</button>
                )}
                {rc.holder && spans[rc.holder] && (
                  <button onClick={() => jump(rc.holder!)}>
                    Resource holder ↗
                  </button>
                )}
              </div>
              {f && (
                <>
                  <h3>Derived · join union B1</h3>
                  <dl>
                    <dt>Task phase union</dt>
                    <dd>{ms(f.measured_ms)}</dd>
                    <dt>Overlap removed</dt>
                    <dd>{ms(f.overlap_ms)}</dd>
                    <dt>Gateway self time</dt>
                    <dd>{ms(f.exclusive_ms)}</dd>
                    <dt>Unexplained excess</dt>
                    <dd>{ms(f.unknown_ms)}</dd>
                  </dl>
                  <p>Phase change vs. baseline maximum</p>
                  {Object.entries(f.excess).map(([k, v]) => (
                    <div className="evMeasure" key={k}>
                      {names[k]}
                      <b>
                        {v > 0 ? "+" : ""}
                        {ms(v)}
                      </b>
                    </div>
                  ))}
                </>
              )}
              <details>
                <summary>Original observation and receipt</summary>
                <pre>
                  {JSON.stringify({ span: selected, receipt: rc }, null, 2)}
                </pre>
              </details>
            </div>
          </div>
        </div>
      ) : tab === 1 ? (
        <div className="evPanel evExplain">
          <h2>
            <GitBranch />
            Candidate order
          </h2>
          <p>
            Rules v3.3 · legacy projection ·{" "}
            {data.legacy.map((x) => x.join(" / ")).join(", ") || "No mechanism"}
          </p>
          <p>Phase rules · {seq(data.rules)}</p>
          <p>Experimental logistic filter · {seq(data.experimental)}</p>
          <p>Sent to verifier · {seq(r.proposals)}</p>
          <p>
            Each proposal needs independent observation support. Combined mode
            reorders all phase candidates. Retrieval and remote inference are
            off.
          </p>
          {r.proposals.map((p) => (
            <div key={p.episode + p.mechanism} className="evRefs">
              <strong>
                {names[p.mechanism]} ·{" "}
                {r.accepted.length ? "Supported" : "Withheld"}
              </strong>
              {p.refs.map((t) => (
                <button key={t} onClick={() => inspect(t)}>
                  {t.slice(0, 8)} ↗
                </button>
              ))}
            </div>
          ))}
        </div>
      ) : (
        <div className="evPanel evExplain">
          <h2>
            <ScanLine />
            Engineering comparison · B1
          </h2>
          <p>
            Traceweld is an independently developed software engineering workbench for synthetic incident investigations. Reported diagnostic results come from synthetic engineering development fixtures with recurring templates. Independent scientific and diagnostic research qualification remains pending. The experimental lightweight ML filter showed no improvement in final diagnostic accuracy over the deterministic path in this comparison. The operational diagnostic worker is outside this release.
          </p>
          <p>
            Engineers specified expected outcomes for 176 synthetic validation
            windows across eight related configurations.
          </p>
          <p>
            Rules v3.3 on the legacy projection matched 32 of 96 positive sets.
            With new receipts the deterministic verifier matched 96 of 96 and
            withheld claims on 80 of 80 controls. Extra measurements change the
            information available.
          </p>
          <p>
            The experimental filter removed 40 rejected proposals. Final
            decisions were identical across the three new paths. No diagnostic
            improvement from ML was observed.
          </p>
        </div>
      )}
      <footer>
        {capture.source} · SHA-256 {r.snapshot} · Local synthetic evidence only
      </footer>
    </>
  );
}
export default function Page() {
  const [index, setIndex] = useState(0),
    [mode, setMode] = useState(0),
    [result, setResult] = useState<{ key: string; data?: Replay }>(),
    [retry, reload] = useState(0);
  const uri = "/api/engineering/replay/" + index + "?mode=" + modes[mode],
    key = uri + "#" + retry;
  useEffect(() => {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 10000);
    let active = true;
    fetch(uri, { signal: controller.signal, cache: "no-store" })
      .then((r) => {
        if (!r.ok) throw Error();
        return r.json();
      })
      .then((data) => {
        if (active) setResult({ key, data });
      })
      .catch(() => {
        if (active) setResult({ key });
      })
      .finally(() => clearTimeout(timeout));
    return () => {
      active = false;
      clearTimeout(timeout);
      controller.abort();
    };
  }, [uri, key]);
  const data = result?.key === key ? result.data : undefined;
  return (
    <main className="evLab">
      <header>
        <strong>
          <Activity />
          Traceweld
        </strong>
        <span>Evidence lab</span>
        <span>Local · Synthetic</span>
      </header>
      <div className="evControls">
        <label>
          Investigation
          <select value={index} onChange={(e) => setIndex(+e.target.value)}>
            {cases.map((x, i) => (
              <option key={x} value={i}>
                {String(i + 1).padStart(2, "0")} · {x}
              </option>
            ))}
          </select>
        </label>
        <label>
          Proposer
          <select value={mode} onChange={(e) => setMode(+e.target.value)}>
            {["Phase rules", "ML filter · experimental", "Combined order"].map(
              (x, i) => (
                <option value={i} key={x}>
                  {x}
                </option>
              ),
            )}
          </select>
        </label>
        <button className="btn" onClick={() => reload(retry + 1)}>
          Replay
        </button>
        {data && (
          <a className="btn" download="traceweld-replay.json" href={uri}>
            <Download size={15} />
            Export
          </a>
        )}
      </div>
      {data ? (
        <Workspace key={key} data={data} index={index} />
      ) : (
        <p role="status">
          {result?.key === key
            ? "Replay unavailable. Start the local Traceweld engineering server and retry."
            : "Reading local capture…"}
        </p>
      )}
    </main>
  );
}
