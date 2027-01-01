import { useLayoutEffect, useRef, useState, type KeyboardEvent } from "react";
import { ChartNoAxesGantt, Table2, ZoomIn, RotateCcw } from "lucide-react";
import type { Track } from "./model";
export function move(e: KeyboardEvent<HTMLElement>) {
  const group = e.currentTarget;
  if (
    !["ArrowUp", "ArrowDown", "Home", "End"].includes(e.key) ||
    !(e.target instanceof HTMLButtonElement)
  )
    return;
  const items = Array.from(
    group.querySelectorAll("button:not(:disabled)"),
  ) as HTMLButtonElement[];
  const pos = items.indexOf(e.target);
  if (pos < 0) return;
  e.preventDefault();
  items[
    e.key === "Home"
      ? 0
      : e.key === "End"
        ? items.length - 1
        : Math.min(
            items.length - 1,
            Math.max(0, pos + (e.key === "ArrowDown" ? 1 : -1)),
          )
  ]?.focus();
}
// Measure real glyphs at the current zoom. Prefer both endpoints, then
// the midpoint, then the quarter marks. Never move a label off its tick.
export function TimeScale({
  labels,
  className,
}: {
  labels: string[];
  className?: string;
}) {
  const ref = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const axis = ref.current!;
    const ticks = Array.from(axis.querySelectorAll("span"));
    function fit() {
      const bounds = axis.getBoundingClientRect();
      const boxes = ticks.map((element) => element.getBoundingClientRect());
      const visible: number[] = [];
      for (const group of [[0], [4], [2], [1, 3]]) {
        if (
          group.every((i) => {
            const box = boxes[i];
            return (
              box.left >= bounds.left - 1 &&
              box.right <= bounds.right + 1 &&
              visible.every(
                (j) =>
                  boxes[j].right + 7 <= box.left ||
                  box.right + 7 <= boxes[j].left,
              )
            );
          })
        )
          visible.push(...group);
      }
      ticks.forEach((element, i) => {
        element.style.visibility = visible.includes(i) ? "visible" : "hidden";
      });
    }
    fit();
    const observer = new ResizeObserver(fit);
    observer.observe(axis);
    ticks.forEach((element) => observer.observe(element));
    return () => observer.disconnect();
  }, []);
  return (
    <div ref={ref} className={className}>
      {labels.map((text, i) => (
        <span key={i} style={{ left: i * 25 + "%" }}>
          {text}
        </span>
      ))}
    </div>
  );
}

export function Plot({
  rows,
  active,
  pick,
  unit = "ms",
}: {
  rows: Track[];
  active: string;
  pick: (id: string) => void;
  unit?: string;
}) {
  const [table, setTable] = useState(false);
  const high = Math.max(1, ...rows.map((x) => x.offset + x.duration));
  const [range, zoom] = useState<[number, number]>([0, high]);
  const [lo, hi] = range;
  const width = hi - lo;
  const pct = (n: number) => (100 * n) / width + "%";
  const precise = Number.isSafeInteger(high);
  const labels = precise
    ? [0, 1, 2, 3, 4].map((step) => {
        // Keep distinct quarter ticks even in a one-nanosecond zoom window.
        const quarters = BigInt(lo) * 4n + BigInt(width) * BigInt(step);
        return (
          String(quarters / 4n) +
          ["", ".25", ".5", ".75"][Number(quarters % 4n)]
        );
      })
    : [];
  return (
    <div className="plot">
      <div className="toolbar">
        <div className="segments">
          <button
            disabled={!precise}
            aria-pressed={precise && !table}
            onClick={() => setTable(false)}
          >
            <ChartNoAxesGantt />
            Waterfall
          </button>
          <button
            aria-pressed={!precise || table}
            onClick={() => setTable(true)}
          >
            <Table2 />
            Table
          </button>
        </div>
        {precise && !table && (
          <div className="tools">
            <span>Offset · {unit}</span>
            <button
              title="Reset zoom"
              aria-label="Reset zoom"
              disabled={lo === 0 && hi === high}
              onClick={() => zoom([0, high])}
            >
              <RotateCcw />
            </button>
          </div>
        )}
      </div>
      {table || !precise ? (
        <div className="scroll">
          <table>
            <caption>
              Relative times in {unit}
              {!precise && " · exact table only, beyond browser plot precision"}
            </caption>
            <thead>
              <tr>
                <th>Span or phase</th>
                <th>Start</th>
                <th>End</th>
                <th>Duration</th>
              </tr>
            </thead>
            <tbody onKeyDown={move}>
              {rows.map((r, i) => (
                <tr key={i}>
                  <td>
                    <button className="link" onClick={() => pick(r.ref)}>
                      {r.name}
                    </button>
                  </td>
                  <td>{r.exact?.offset_ns ?? r.offset}</td>
                  <td>
                    {r.exact
                      ? String(
                          BigInt(r.exact.offset_ns) +
                            BigInt(r.exact.duration_ns),
                        )
                      : r.offset + r.duration}
                  </td>
                  <td>{r.exact?.duration_ns ?? r.duration}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <>
          <div className="axis">
            <span>Span / phase</span>
            <TimeScale labels={labels} />
            <span>Duration</span>
          </div>
          <ol onKeyDown={move}>
            {rows.map((r, i) => {
              const start = Math.max(lo, r.offset),
                end = Math.min(hi, r.offset + r.duration);
              const outside = end < start;
              const title =
                r.name +
                " · +" +
                r.offset +
                " " +
                unit +
                " · " +
                r.duration +
                " " +
                unit +
                (outside ? " · outside range" : "");
              return (
                <li className="track" key={i}>
                  <button
                    className="line"
                    title={title}
                    aria-pressed={active === r.ref}
                    onClick={() => pick(r.ref)}
                  >
                    <span style={{ paddingLeft: Math.min(3, r.depth) * 12 }}>
                      {r.depth > 0 && <i aria-hidden>└</i>}
                      {r.name}
                      <span className="srOnly">
                        {" "}
                        at +{r.exact?.offset_ns ?? r.offset} {unit}
                      </span>
                    </span>
                    <span className="evTrack">
                      {outside ? (
                        "—"
                      ) : (
                        <i
                          className={r.tone}
                          style={{
                            left: pct(start - lo),
                            width: pct(end - start),
                          }}
                        />
                      )}
                    </span>
                    <span>
                      {r.exact?.duration_ns ?? r.duration} {unit}
                    </span>
                  </button>
                  <button
                    aria-label={"Zoom to " + r.name}
                    title="Zoom to interval"
                    disabled={
                      !r.duration ||
                      (lo === r.offset && hi === r.offset + r.duration)
                    }
                    onClick={() => zoom([r.offset, r.offset + r.duration])}
                  >
                    <ZoomIn />
                  </button>
                </li>
              );
            })}
          </ol>
          <div className="range">
            <label>
              From
              <input
                type="range"
                min={0}
                max={Math.max(0, high - 1)}
                value={lo}
                onChange={(e) => zoom([Math.min(+e.target.value, hi - 1), hi])}
              />
            </label>
            <span>
              {lo} – {hi} {unit}
            </span>
            <label>
              To
              <input
                type="range"
                min={1}
                max={high}
                value={hi}
                onChange={(e) => zoom([lo, Math.max(lo + 1, +e.target.value)])}
              />
            </label>
          </div>
        </>
      )}
    </div>
  );
}
