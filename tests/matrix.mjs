import { contrast } from "./contrast.mjs";
import assert from "node:assert/strict";
import { resolve, join } from "node:path";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { serve, launch, AxeBuilder } from "./surface.mjs";
const dir = resolve(process.argv[2]);
const output = join(dir, process.argv[3] || "screens");
await mkdir(output, { recursive: true });
const { origin, stop } = await serve();
const failed = [];
const screenshots = [];
const findings = [];
const colors = [];
function check(ok, label) {
  if (!ok) {
    failed.push(label);
    console.error(label);
  }
}
try {
  for (const name of ["chromium", "firefox", "webkit"]) {
    let browser;
    try {
      browser = await launch(name);
      console.log(name, browser.version());
      const context = await browser.newContext({
        viewport: { width: 1280, height: 900 },
        colorScheme: "light",
        reducedMotion: "reduce",
        acceptDownloads: true,
      });
      const page = await context.newPage();
      page.setDefaultTimeout(6000);
      page.on("pageerror", (error) => check(false, name + " " + error.message));
      await context.route("**/*", (route) => {
        if (new URL(route.request().url()).origin === origin)
          return route.continue();
        check(false, name + " outside request");
        return route.abort();
      });
      const button = (text) =>
        page.getByRole("button", { name: text, exact: true });
      const click = async (text) => button(text).click();
      async function capture(tag, axe = false) {
        const filename = name + "-" + tag;
        await page.evaluate(
          () =>
            new Promise((done) =>
              requestAnimationFrame(() => requestAnimationFrame(() => done())),
            ),
        );
        colors.push(await contrast(page, filename));
        for (const sample of colors.at(-1).samples)
          check(
            sample.pass,
            filename + " contrast " + sample.selector + " " + sample.value,
          );
        await page.screenshot({ path: join(output, filename + ".png") });
        screenshots.push(filename);
        const over = await page.evaluate(() =>
          [
            document.documentElement,
            ...document.querySelectorAll(
              ".content,header,.inspector,.workspace",
            ),
          ]
            .filter((x) => x.clientWidth && x.scrollWidth > x.clientWidth + 1)
            .map((x) => [x.className, x.scrollWidth, x.clientWidth]),
        );
        check(!over.length, filename + " overflow " + JSON.stringify(over));
        const overlap = await page
          .locator(".axis div, .scale")
          .evaluateAll((axes) =>
            axes.some((axis) => {
              const boxes = [...axis.children]
                .filter(
                  (tick) => getComputedStyle(tick).visibility === "visible",
                )
                .map((tick) => tick.getBoundingClientRect());
              return (
                boxes.length < 1 ||
                boxes.some(
                  (box, i) => i > 0 && boxes[i - 1].right + 4 > box.left,
                )
              );
            }),
          );
        check(!overlap, filename + " unreadable time scale");
        if (axe) {
          const result = await new AxeBuilder({ page })
            .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
            .analyze();
          const violations = result.violations.map((v) => [
            v.id,
            v.nodes.map((n) => [n.target, n.failureSummary]),
          ]);
          const specific = [];
          for (const rule of result.incomplete) {
            for (const node of rule.nodes) {
              const el = page.locator(node.target[0]).first();
              const details = await el.evaluate((x) => ({
                selector: [x.parentElement.parentElement, x.parentElement, x]
                  .map((y) => y.localName + "." + [...y.classList].join("."))
                  .join(" "),
                text: x.textContent.slice(0, 100),
              }));
              const sample = colors
                .at(-1)
                .samples.find(
                  (s) => s.selector === details.selector && s.kind === "text",
                );
              specific.push({
                rule: rule.id,
                target: node.target,
                details,
                sample,
              });
              check(
                !!sample?.pass,
                filename + " missing rendered contrast " + details.selector,
              );
            }
          }
          findings.push({
            specific,
            filename,
            violations,
            passes: result.passes.length,
            manual: result.incomplete.map((i) => i.id),
            review: result.incomplete.map((i) => ({
              rule: i.id,
              nodes: i.nodes.map((x) => [x.target, x.failureSummary]),
            })),
          });
          check(
            !violations.length,
            filename + " axe " + violations.map((v) => v[0]),
          );
        }
      }
      await page.goto(origin);
      assert.equal(page.url(), origin + "/evidence/");
      await page
        .getByRole("heading", { name: "Parallel operations" })
        .waitFor();
      for (const w of [1280, 1920, 768, 320, 360]) {
        await page.setViewportSize({ width: w, height: w === 360 ? 800 : 950 });
        await capture(String(w), w === 1280 || w === 360);
      }
      await page.locator(".narrow.inspectButton").focus();
      await page.keyboard.press("Enter");
      await page.locator(".inspector").waitFor();
      await capture("inspector", true);
      await page.keyboard.press("Escape");
      assert.ok(
        await page
          .locator(".narrow.inspectButton")
          .evaluate((el) => el === document.activeElement),
      );
      await page.setViewportSize({ width: 1280, height: 900 });
      await page.evaluate(() => (document.documentElement.style.zoom = "200%"));
      await page.waitForFunction(() => document.body.offsetWidth === 640);
      await capture("zoom200");
      await page.evaluate(() => (document.documentElement.style.zoom = ""));
      await click("Toggle theme");
      await capture("dark", true);
      await page.locator(".finding").first().hover();
      await page.keyboard.press("Tab");
      colors.push(await contrast(page, name + "-dark-hover-focus"));
      await click("Toggle theme");
      await page.locator(".finding").last().focus();
      await page.keyboard.press("Enter");
      await page
        .locator(".finding")
        .last()
        .evaluate((el) => {
          if (el.getAttribute("aria-pressed") !== "true")
            throw Error("finding selection");
        });
      const witness = await page
        .locator(".binding button")
        .first()
        .getAttribute("title");
      await page.locator(".binding button").first().click();
      await page.getByText(witness, { exact: true }).waitFor();
      await click("Zoom to Query");
      await click("Reset zoom");
      await click("Table");
      await page.getByText("Relative times in ms").waitFor();
      await click("Observations");
      await page.locator(".record").first().focus();
      await page.keyboard.press("ArrowDown");
      await page.keyboard.press("Enter");
      assert.equal(
        await page.locator(".record").nth(1).getAttribute("aria-pressed"),
        "true",
      );
      await click("Compare");
      await page.locator(".mode select").selectOption("1");
      await capture("compare");
      if (name === "chromium") {
        let decisions = 0,
          claims = 0,
          withheld = 0;
        for (let i = 0; i < 18; i++) {
          await page.locator(".rail li button").nth(i).click();
          await page.waitForFunction(
            (index) =>
              document
                .querySelectorAll(".rail li button")
                [index].getAttribute("aria-current") === "true" &&
              !document.querySelector(".message"),
            i,
          );
          for (const [m, mode] of [
            "deterministic",
            "learned",
            "combined",
          ].entries()) {
            await page.locator(".mode select").selectOption(String(m));
            const res = await context.request.get(
              origin + "/api/engineering/replay/" + i + "?mode=" + mode,
            );
            const { report, capture } = await res.json();
            const buttons = page.locator(".finding");
            assert.equal(await buttons.count(), report.accepted.length);
            if (report.abstention) {
              withheld++;
              for (const tip of report.abstention.next_measurement)
                assert.ok(
                  (await page.locator(".inspector").innerText()).includes(tip),
                );
            }
            for (const [j, claim] of report.accepted.entries()) {
              await buttons.nth(j).click();
              const observed = await page
                .locator(".inspector .section")
                .first()
                .locator(".binding button")
                .evaluateAll((elements) => elements.map((el) => el.title));
              assert.deepEqual(
                [...new Set(observed)].sort(),
                [...claim.evidence.support].sort(),
              );
              assert.ok(observed.every((id) => capture.receipts[id]));
              claims++;
            }
            decisions++;
          }
        }
        console.log({ decisions, claims, withheld });
      }
      await page.locator(".rail li button").nth(14).click();
      await page.getByRole("heading", { name: "Counter mismatch" }).waitFor();
      for (const theme of ["light", "dark"]) {
        await button("Guided tour").hover();
        await button("Guided tour").focus();
        await capture("conflict-" + theme);
        await click("Toggle theme");
      }
      // Tour via keyboard only.
      await button("Guided tour").focus();
      await page.keyboard.press("Enter");
      await button("Next").waitFor();
      for (const title of ["Producer gap", "Trace observations"]) {
        await page.waitForFunction(() => !document.querySelector(".message"));
        await button("Next").focus();
        await page.keyboard.press("Enter");
        await page.getByRole("heading", { name: title }).waitFor();
        await capture(title.replaceAll(" ", "-"), true);
      }
      await button("Finish").focus();
      await page.keyboard.press("Enter");
      const input = page.locator("input[type=file]");
      async function upload(buffer) {
        await input.setInputFiles({
          name: "PRIVATE-CANARY.json",
          mimeType: "application/json",
          buffer,
        });
      }
      await upload(Buffer.from('{"PRIVATE-CANARY":'));
      await page.locator("main [role=alert]").waitFor();
      check(
        !(await page.locator("body").innerText()).includes("PRIVATE-CANARY"),
        "canary error leak",
      );
      await click("Dismiss");
      const measured = JSON.parse(
        await readFile(join(dir, "instrumented.otlp.json")),
      );
      measured.resourceSpans[0].scopeSpans[0].spans[0].name =
        "PRIVATE-CANARY".repeat(200);
      await upload(Buffer.from(JSON.stringify(measured)));
      await page.getByText(/user · OTLP/i).waitFor();
      await page.setViewportSize({ width: 360, height: 800 });
      await capture("long-label");
      await page.setViewportSize({ width: 1280, height: 900 });
      async function save(which) {
        await click("Export");
        const dl = page.waitForEvent("download");
        await click(which);
        const file = await dl;
        const bytes = await readFile(await file.path());
        check(!bytes.includes("PRIVATE-CANARY"), name + " export leak");
        return bytes;
      }
      const summary = JSON.parse(await save("Download summary"));
      assert.equal(summary.mode, null);
      assert.ok(!summary.claims);
      const bundle = await save("Export bundle");
      assert.equal(JSON.parse(bundle).bundle.report, null);
      await click("Clear local evidence");
      await page
        .getByRole("heading", { name: "Parallel operations" })
        .waitFor();
      assert.equal(await button("Local bundle").count(), 0);
      await upload(bundle);
      await page.getByRole("heading", { name: "Trace observations" }).waitFor();
      await input.setInputFiles(join(dir, "native.bundle.json"));
      await page.getByRole("heading", { name: "Checkout evidence" }).waitFor();
      await page.locator(".mode select").selectOption("2");
      const native = await save("Export bundle");
      assert.equal(JSON.parse(native).bundle.mode, "combined");
      await upload(native);
      await page.waitForFunction(() => !document.querySelector(".message"));
      assert.equal(await page.locator(".mode select").inputValue(), "2");
      await click("Clear local evidence");
      await page
        .getByRole("heading", { name: "Parallel operations" })
        .waitFor();
      await page.locator(".mode select").selectOption("1");
      const replay = await save("Export replay");
      assert.equal(JSON.parse(replay).replay.mode, "learned");
      await upload(replay);
      await page.waitForFunction(() => !document.querySelector(".message"));
      assert.equal(await page.locator(".mode select").inputValue(), "1");
      await page.route("**/replay/0?*", async (route) => {
        await new Promise((resolve) => setTimeout(resolve, 400));
        await route.continue().catch(() => {});
      });
      await page.getByText("Reserve latency").click();
      await click("Cancel");
      await page.getByText("Reserve latency").click();
      await page.getByText("Quiet window").click();
      await page
        .getByText("No material symptom", { exact: true })
        .first()
        .waitFor();
      await page.waitForTimeout(520);
      assert.equal(await page.locator("h1").innerText(), "Quiet window");
      await page.route("**/replay/1?*", (route) =>
        route.fulfill({
          json: {},
          headers: { "X-Traceweld-Schema": "replay-1" },
        }),
      );
      await page.getByText("Background activity").click();
      await page.locator("main [role=alert]").waitFor();
      assert.equal(await page.locator("h1").innerText(), "Quiet window");
      await click("Dismiss");
      await page.route("**/engineering/open", async (route) => {
        await new Promise((resolve) => setTimeout(resolve, 300));
        await route.continue().catch(() => {});
      });
      await upload(bundle);
      await click("Cancel");
      await page.waitForTimeout(400);
      assert.equal(await button("Local bundle").count(), 0);
      assert.deepEqual(
        await page.evaluate(async () => [
          localStorage.length,
          sessionStorage.length,
          (await indexedDB.databases()).length,
          (await caches.keys()).length,
        ]),
        [0, 0, 0, 0],
      );
      await page.reload();
      await page
        .getByRole("heading", { name: "Parallel operations" })
        .waitFor();
      await context.close();
      console.log(name, "interactions passed");
    } catch (e) {
      check(false, name + " " + String(e));
    } finally {
      await browser?.close();
    }
  }
} finally {
  stop();
  await writeFile(join(output, "contrast.json"), JSON.stringify(colors));
  await writeFile(
    join(output, "report.json"),
    JSON.stringify({ findings, screenshots, failed }, null, 2),
  );
}
if (failed.length) process.exitCode = 1;
