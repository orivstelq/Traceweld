import { execFileSync } from "node:child_process";
import { resolve } from "node:path";
import { expect, test } from "vitest";
import {
  modes,
  packets,
  synthetic,
  openResponse,
} from "../app/evidence/contracts";
import { compare, summary, state } from "../app/evidence/model";
const root = resolve(process.cwd(), "../..");
const { demos, local } = JSON.parse(
  execFileSync(
    resolve(root, ".venv/bin/python"),
    [
      "-c",
      `
import json
from traceweld.workbench.api import render
from traceweld.workbench.files import decode, MODES
from traceweld.offline.examples import example
print(json.dumps(dict(demos=[[render(i,m).decode() for m in MODES] for i in range(18)],
    local=[decode(example(k)[0],False) for k in ("native","incomplete")])))
`,
    ],
    { cwd: root, maxBuffer: 6 * 1024 * 1024 },
  ).toString(),
) as { demos: string[][]; local: unknown[] };
test.each(Array.from({ length: 18 }, (_, i) => i))(
  "immutable replay %i and its exact citations",
  (i) => {
    const session = synthetic(demos[i], i);
    if (session.type !== "checkout") throw Error();
    for (const [j, r] of session.runs.entries()) {
      expect(r.mode).toBe(modes[j]);
      expect(JSON.parse(session.raw[j]).replay).toEqual(
        JSON.parse(demos[i][j]),
      );
      expect(summary(session, j).mode).toBe(r.mode);
      expect(state(r.report)).toBeTruthy();
      if (!r.report.accepted.length)
        expect(r.report.abstention?.next_measurement.length).toBeGreaterThan(0);
      if (i === 12 && j === 1)
        expect(compare(session.runs[0], r)).toMatchObject({
          changed: false,
          missing: true,
          filtered: [expect.anything()],
        });
    }
  },
);
test("reject drift, forged support and cross-mode swaps", () => {
  expect(() => synthetic([...demos[0]].reverse(), 0)).toThrow();
  expect(() => synthetic([demos[1][0], ...demos[0].slice(1)], 0)).toThrow();
  const report = JSON.parse(demos[2][0]);
  report.report.accepted[0].evidence.support[0] = "a".repeat(24);
  expect(() =>
    synthetic([JSON.stringify(report), ...demos[2].slice(1)], 2),
  ).toThrow();
});
test("real envelope schema and observation boundary", () => {
  for (const data of local) {
    const item = openResponse.parse(data);
    if (!("packets" in item)) throw Error();
    const session = packets(item.packets, item.selected);
    if (session.type === "trace") {
      expect(summary(session, 0)).not.toHaveProperty("claims");
      const bad = JSON.parse(session.raw);
      bad.bundle.report = JSON.parse(demos[0][0]).report;
      expect(() => packets([JSON.stringify(bad)], null)).toThrow();
    } else expect(session.runs).toHaveLength(3);
  }
});
test("missing support and rounded offsets fail closed", () => {
  const item = JSON.parse(demos[2][0]);
  item.report.accepted[0].evidence.support.pop();
  expect(() =>
    synthetic([JSON.stringify(item), ...demos[2].slice(1)], 2),
  ).toThrow();
  const raw = openResponse.parse(local[1]);
  if (!("packets" in raw)) throw Error();
  const packet = JSON.parse(raw.packets[0]);
  packet.bundle.timing.waterfall[0].offset_ns = "1";
  expect(() => packets([JSON.stringify(packet)], null)).toThrow();
});
test("withheld explanations cannot cite an absent observation", () => {
  const window = demos.find(
    (runs) => JSON.parse(runs[0]).report.unresolved.length,
  );
  if (!window) throw Error("missing withheld fixture");
  const item = JSON.parse(window[0]);
  item.report.unresolved[0].evidence.support.push("a".repeat(24));
  expect(() =>
    synthetic(
      [JSON.stringify(item), ...window.slice(1)],
      demos.indexOf(window),
    ),
  ).toThrow();
});
test("recorded lease owners remain part of holder evidence", () => {
  const item = JSON.parse(demos[5][0]);
  const binding = item.report.accepted[0].evidence;
  const owner = item.capture.receipts[binding.witnesses[0]].holder;
  expect(binding.support).toContain(owner);
  binding.support.splice(binding.support.indexOf(owner), 1);
  expect(() =>
    synthetic([JSON.stringify(item), ...demos[5].slice(1)], 5),
  ).toThrow();
});
