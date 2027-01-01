// Run from the public project root after the static build and example imports.
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { spawn } from "node:child_process";
import { readFile } from "node:fs/promises";
import { once } from "node:events";
import { resolve } from "node:path";
const { chromium } = createRequire(resolve("apps/web/package.json"))(
  "@playwright/test",
);
const browser = await chromium.launch({
  executablePath: process.env.TW_CHROMIUM,
});
console.log(browser.version());
try {
  for (const kind of ["incomplete", "instrumented", "native"]) {
    const file = resolve(process.argv[2], kind + ".bundle.json");
    const server = spawn(
      ".venv/bin/python",
      [
        "-c",
        `
from pathlib import Path
import sys,socket,uvicorn
from traceweld.workbench.__main__ import workstation
with socket.socket() as sock:
    sock.bind(("127.0.0.1",0))
    sock.listen()
    print(sock.getsockname()[1],flush=True)
    uvicorn.Server(uvicorn.Config(workstation(Path("apps/web/out"),Path(sys.argv[1])),access_log=False,log_level="error")).run(sockets=[sock])
`,
        file,
      ],
      { stdio: ["ignore", "pipe", "inherit"] },
    );
    try {
      const port = await Promise.race([
        once(server.stdout, "data").then(([line]) => Number(line)),
        once(server, "exit").then(() => {
          throw Error("server exited");
        }),
      ]);
      const origin = "http://127.0.0.1:" + port;
      const page = await browser.newPage({ acceptDownloads: true });
      const errors = [];
      page.on("pageerror", (e) => errors.push(e.message));
      await page.route("**/*", (route) => {
        if (new URL(route.request().url()).origin === origin)
          return route.continue();
        errors.push("external request");
        return route.abort();
      });
      await page.goto(origin);
      assert.equal(page.url(), origin + "/evidence/");
      await page
        .getByRole("heading", {
          name: kind === "native" ? "Checkout evidence" : "Trace observations",
        })
        .waitFor();
      if (kind === "native") await page.getByText(/Witnesses ·/).waitFor();
      else {
        assert.equal(
          await page.locator(".evTrack").count(),
          kind === "instrumented" ? 2 : 1,
        );
        if (kind === "incomplete")
          await page.getByText(/missing parent/).waitFor();
      }
      await page.getByRole("button", { name: "Export", exact: true }).click();
      const download = page.waitForEvent("download");
      await page.getByText("Export bundle").click();
      assert.deepEqual(
        await readFile(await (await download).path()),
        await readFile(file),
      );
      await page.setViewportSize({ width: 390, height: 844 });
      await page.waitForFunction(() =>
        document.body.hasAttribute("data-below-680"),
      );
      assert.ok(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      );
      await page.getByRole("button", { name: "Investigations" }).click();
      await page.getByRole("button", { name: "Synthetic replays" }).click();
      await page
        .getByRole("heading", { name: "Parallel operations" })
        .waitFor();
      await page.getByRole("button", { name: "Investigations" }).click();
      await page.getByRole("button", { name: "Local bundle" }).click();
      await page
        .getByRole("heading", {
          name: kind === "native" ? "Checkout evidence" : "Trace observations",
        })
        .waitFor();
      assert.deepEqual(
        await page.evaluate(async () => [
          localStorage.length,
          sessionStorage.length,
          (await indexedDB.databases()).length,
          (await caches.keys()).length,
        ]),
        [0, 0, 0, 0],
      );
      assert.deepEqual(errors, []);
      await page.close();
      console.log(kind, "OK");
    } finally {
      server.kill();
    }
  }
} finally {
  await browser.close();
}
