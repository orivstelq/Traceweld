import assert from "node:assert/strict";
import { launch, serve, AxeBuilder } from "./surface.mjs";
import { readFile, writeFile } from "node:fs/promises";
import { resolve } from "node:path";
import { createHash } from "node:crypto";
const base = process.argv[2],
  dir = resolve(process.argv[3]),
  site = resolve(process.argv[4], "traceweld");
const demo = new URL("/traceweld/evidence/", base).href;
const records = new URL("/traceweld/recordings/", base);
const server = await serve();
const results = [];
try {
  const hash = (b) => createHash("sha256").update(b).digest("hex");
  const manifest = JSON.parse(
    await readFile(resolve(site, "recordings/index.json")),
  );
  assert.equal(manifest.revision, (await readFile("REVISION", "utf8")).trim());
  const served = async (name) => {
    const result = await fetch(new URL(name, records), { redirect: "error" });
    assert.equal(result.status, 200);
    return Buffer.from(await result.arrayBuffer());
  };
  assert.deepEqual(JSON.parse(await served("index.json")), manifest);
  for (const [key, sha] of Object.entries(manifest.files)) {
    const raw = await readFile(resolve(site, "recordings", key + ".json"));
    assert.equal(hash(raw), sha);
    assert.equal(hash(await served(key + ".json")), sha);
    const entries = JSON.parse(raw);
    if (key === "trace") {
      const r = await fetch(server.origin + "/api/engineering/open", {
        method: "POST",
        headers: {
          Origin: server.origin,
          "Content-Type": "application/json",
          "X-Traceweld-File": "bundle",
        },
        body: entries[0],
      });
      assert.deepEqual((await r.json()).packets, entries);
    } else {
      for (const [i, m] of ["deterministic", "learned", "combined"].entries()) {
        const r = await fetch(
          server.origin + "/api/engineering/replay/" + key + "?mode=" + m,
        );
        assert.equal(await r.text(), entries[i]);
      }
    }
  }
  assert.equal(Object.keys(manifest.files).length, 19);
  for (const engine of ["chromium", "firefox", "webkit"]) {
    const b = await launch(engine);
    try {
      const context = await b.newContext({
        viewport: { width: 1280, height: 950 },
        reducedMotion: "reduce",
      });
      const p = await context.newPage();
      p.setDefaultTimeout(7000);
      const errors = [];
      p.on("pageerror", (e) => errors.push(e.message));
      p.on("console", (m) => {
        if (m.type() === "error") errors.push(m.text().slice(0, 150));
      });
      p.on("response", (r) => {
        if (r.status() >= 400) errors.push(r.url());
      });
      await p.route("**/*", (r) => {
        if (
          !r.request().url().startsWith(base) ||
          r.request().method() !== "GET"
        ) {
          errors.push(r.request().url());
          return r.abort();
        }
        return r.continue();
      });
      await p.goto(base);
      assert.equal(await p.locator(".go").evaluate((a) => a.href), demo);
      assert.match(await p.locator("#install").innerText(), /v0\.2\.0/);
      assert.doesNotMatch(
        await p.locator("body").innerText(),
        /@@[A-Z]+@@|v0\.1\.1/,
      );
      await p.emulateMedia({ colorScheme: "dark" });
      const dark = await new AxeBuilder({ page: p })
        .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
        .analyze();
      assert.deepEqual(
        dark.violations.map((v) => v.id),
        [],
      );
      await p.emulateMedia({ colorScheme: "light" });
      const links = await p
        .locator("a")
        .evaluateAll((es) => es.map((a) => a.href));
      for (const link of links.filter((x) => x.startsWith(base))) {
        const u = new URL(link);
        assert.ok((await p.request.get(link)).ok());
        if (u.pathname === new URL(base).pathname && u.hash)
          assert.equal(await p.locator(u.hash).count(), 1);
      }
      for (const width of [320, 360, 768, 1920, 1280]) {
        await p.setViewportSize({ width, height: 920 });
        assert.ok(
          await p.evaluate(
            () => document.documentElement.scrollWidth <= innerWidth,
          ),
        );
        if ([360, 1280].includes(width))
          await p.screenshot({
            path: resolve(dir, engine + "-site-" + width + ".png"),
            fullPage: true,
          });
      }
      const axe = await new AxeBuilder({ page: p })
        .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
        .analyze();
      assert.deepEqual(
        axe.violations.map((v) => v.id),
        [],
      );
      await p.locator(".go").focus();
      await p.keyboard.press("Enter");
      await p.getByRole("heading", { name: "Parallel operations" }).waitFor();
      assert.equal(await p.locator("input[type=file],.open,dialog").count(), 0);
      const toggle = p.getByRole("button", { name: "Toggle theme" });
      await toggle.focus();
      await p.keyboard.press("Enter");
      await p.locator('html[data-theme="dark"]').waitFor();
      await toggle.click();
      await p.locator(".finding").last().click();
      await p.locator(".binding button").first().click();
      await p.getByRole("button", { name: "Compare", exact: true }).click();
      await p.locator(".mode select").selectOption("1");
      for (const [hash, title] of [
        ["gap", "Producer gap"],
        ["trace", "Trace observations"],
        ["conflict", "Counter mismatch"],
      ]) {
        await p.goto(demo + "#" + hash);
        await p.reload();
        await p.getByRole("heading", { name: title }).waitFor();
        if (hash === "conflict") {
          const failed = p
            .getByRole("button", { name: /Failed checks/ })
            .first();
          const id = await failed.getAttribute("title");
          assert.ok(id);
          await failed.click();
          await p.getByText(id, { exact: true }).waitFor();
        }
      }
      await p.setViewportSize({ width: 360, height: 800 });
      await p.getByRole("button", { name: "Investigations" }).click();
      await p.locator(".rail li button").nth(2).click();
      await p.getByRole("heading", { name: "Parallel operations" }).waitFor();
      await p.locator(".narrow.inspectButton").click();
      await p.keyboard.press("Escape");
      await p.getByRole("button", { name: "Guided tour" }).click();
      for (const heading of ["Producer gap", "Trace observations"]) {
        await p.getByRole("button", { name: "Next", exact: true }).click();
        await p.getByRole("heading", { name: heading }).waitFor();
      }
      assert.deepEqual(errors, []);
      results.push({
        engine,
        version: b.version(),
        links,
        axe: axe.incomplete.map((v) => v.id),
      });
      console.log("PASS", engine, "preview");
    } finally {
      await b.close();
    }
  }
} finally {
  server.stop();
  await writeFile(
    resolve(dir, "preview.json"),
    JSON.stringify(results, null, 2),
  );
}
