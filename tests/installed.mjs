import { readFile } from "node:fs/promises";
import assert from "node:assert/strict";
import { launch } from "./surface.mjs";
const browser = await launch("chromium");
const origin = "http://127.0.0.1:4172";
try {
  const page = await browser.newPage();
  const issues = [];
  page.on("pageerror", (e) => issues.push(e.message));
  await page.route("**/*", (route) => {
    if (new URL(route.request().url()).origin !== origin) {
      issues.push("external");
      return route.abort();
    }
    return route.continue();
  });
  page.on("response", (r) => {
    if (!r.ok() && r.status() !== 307) issues.push(r.status());
  });
  await page.goto(origin);
  await page
    .getByRole("heading", {
      name:
        process.argv[2] === "previous"
          ? "Reserve latency"
          : process.argv[2] === "trace"
            ? "Trace observations"
            : "Parallel operations",
    })
    .waitFor({ timeout: 8000 });
  if (process.argv[2] === "trace") {
    await page.getByRole("button", { name: "Export", exact: true }).click();
    const saved = page.waitForEvent("download");
    await page.getByText("Export bundle", { exact: true }).click();
    assert.deepEqual(
      await readFile(await (await saved).path()),
      await readFile(process.argv[3]),
    );
  }
  assert.deepEqual(issues, []);
  assert.equal(page.url(), origin + "/evidence/");
  console.log("PASS installed Chromium", process.argv[2]);
} finally {
  await browser.close();
}
