import { readFile, writeFile } from "node:fs/promises";
import { resolve } from "node:path";
import assert from "node:assert/strict";
import { serve, launch } from "./surface.mjs";
const dir = resolve(process.argv[2]);
const { origin, stop } = await serve();
const browser = await launch("chromium");
const timings = [],
  errors = [];
try {
  const context = await browser.newContext({ acceptDownloads: true });
  const p = await context.newPage();
  const session = await context.newCDPSession(p);
  await session.send("Performance.enable");
  p.setDefaultTimeout(15000);
  const memory = async () => {
    await session.send("HeapProfiler.collectGarbage");
    const { metrics } = await session.send("Performance.getMetrics");
    return Object.fromEntries(
      metrics
        .filter((x) =>
          ["JSHeapUsedSize", "Nodes", "Documents"].includes(x.name),
        )
        .map((x) => [x.name, x.value]),
    );
  };
  await context.route("**/*", (route) => {
    const url = route.request().url();
    if (url.includes("TW-PRIVATE") || new URL(url).origin !== origin) {
      errors.push("outbound");
      return route.abort();
    }
    return route.continue();
  });
  p.on("pageerror", (e) => errors.push(e.message));
  p.on("console", (m) => {
    if (m.text().includes("TW-PRIVATE")) errors.push("console");
  });
  const btn = (name) => p.getByRole("button", { name, exact: true });
  const upload = async (buffer) =>
    p
      .locator("input[type=file]")
      .setInputFiles({
        name: "TW-PRIVATE.json",
        mimeType: "application/json",
        buffer,
      });
  const heading = async (name) =>
    p.getByRole("heading", { name, exact: true }).first().waitFor();
  const open = async (b) => {
    await upload(b);
    await heading("Trace observations");
    await p.locator(".message").waitFor({ state: "hidden" });
  };
  const clear = async () => {
    await btn("Clear local evidence").click();
    await heading("Parallel operations");
  };
  async function save() {
    await btn("Export").click();
    const event = p.waitForEvent("download");
    await btn("Export bundle").click();
    const bytes = await readFile(await (await event).path());
    assert.ok(!bytes.includes("TW-PRIVATE"));
    return bytes;
  }
  const start = performance.now();
  await p.goto(origin);
  await heading("Parallel operations");
  timings.push({
    firstUseful: performance.now() - start,
    initial: await memory(),
  });
  for (const k of ["instrumented", ...process.argv.slice(3)]) {
    const raw = await readFile(resolve(dir, k + ".otlp.json"));
    await open(raw);
    const packet = await save();
    const obj = JSON.parse(packet).bundle;
    assert.equal(obj.level, "observation");
    assert.equal(obj.report, null);
    assert.equal(obj.timing.dependencies.length, 1);
    await clear();
    await open(packet);
    assert.deepEqual(await save(), packet);
    await clear();
    console.log(k, raw.length, packet.length, obj.facts.spans.length, "PASS");
  }
  function example(n, deep) {
    return Buffer.from(
      JSON.stringify({
        resourceSpans: [
          {
            scopeSpans: [
              {
                spans: Array.from({ length: n }, (_, i) => ({
                  traceId: "a".repeat(32),
                  spanId: (i + 1).toString(16).padStart(16, "0"),
                  name: "TW-PRIVATE-" + (i % 3),
                  parentSpanId: i
                    ? (deep ? i : 1).toString(16).padStart(16, "0")
                    : "",
                  startTimeUnixNano: String(1000000000000000000n + BigInt(i)),
                  endTimeUnixNano: String(1000000000000100000n - BigInt(i)),
                })),
              },
            ],
          },
        ],
      }),
    );
  }
  for (const n of [2, 20, 100, 1024, 2, 2, 2, 2, 2, 2, 2, 2]) {
    const buf = example(n, n === 1024);
    const t = performance.now();
    await open(buf);
    assert.equal(await p.locator(".track").count(), n);
    const render = performance.now() - t;
    const now = performance.now();
    await btn("Table").click();
    await p.getByText("Relative times in ns").waitFor();
    const interaction = performance.now() - now;
    assert.equal(
      await p.locator(".plot tbody tr").nth(1).locator("td").nth(1).innerText(),
      "1",
    );
    assert.ok(!(await p.locator("body").innerText()).includes("TW-PRIVATE"));
    const packet = await save();
    assert.equal(
      JSON.parse(packet).bundle.facts.spans[1].start_ns,
      "1000000000000000001",
    );
    await p.locator(".rail li button").first().click();
    await heading("Reserve latency");
    await btn("Local bundle").click();
    await heading("Trace observations");
    await clear();
    timings.push({
      n,
      bytes: buf.length,
      render,
      interaction,
      afterClear: await memory(),
    });
  }
  const delayed = async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 600));
    await route.continue().catch(() => {});
  };
  await open(example(2, false));
  await p.route("**/engineering/open", delayed);
  await upload(example(3, false));
  await btn("Clear local evidence").click();
  await heading("Parallel operations");
  await p.waitForTimeout(720);
  assert.equal(await btn("Local bundle").count(), 0);
  await p.unroute("**/engineering/open", delayed);
  await p.locator(".mode select").selectOption("2");
  await p.route("**/replay/0?*", delayed);
  await p.locator(".rail li button").first().click();
  await btn("Cancel").click();
  await p.locator(".mode select").selectOption("1");
  await p.waitForTimeout(700);
  assert.equal(await p.locator(".mode select").inputValue(), "1");
  await p.route("**/replay/1?*", async (r) => {
    await new Promise((resolve) => setTimeout(resolve, 10500));
    await r.abort().catch(() => {});
  });
  await p.locator(".rail li button").nth(1).click();
  await p.getByText(/Request timed out/).waitFor();
  await btn("Dismiss").click();
  await heading("Parallel operations");
  assert.deepEqual(
    await p.evaluate(async () => [
      localStorage.length,
      sessionStorage.length,
      (await indexedDB.databases()).length,
      (await caches.keys()).length,
    ]),
    [0, 0, 0, 0],
  );
  assert.deepEqual(errors, []);
  console.log(
    "PASS reset, timeout, stale completion, offline, exact nanoseconds and retained memory cycles",
  );
} finally {
  await writeFile(
    resolve(dir, "interaction.json"),
    JSON.stringify({ timings, errors }, null, 2),
  );
  await browser.close();
  stop();
}
