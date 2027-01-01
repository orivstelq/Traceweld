import { createRequire } from "node:module";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { resolve, join } from "node:path";
import { tmpdir } from "node:os";
import { existsSync, mkdirSync, mkdtempSync } from "node:fs";
const fromWeb = createRequire(resolve("apps/web/package.json"));
const tools = fromWeb("@playwright/test");
export const { AxeBuilder } = fromWeb("@axe-core/playwright");
export function launch(engine) {
  const bin = process.env["TW_" + engine.toUpperCase()];
  if (bin && !existsSync(bin))
    throw Error("Missing browser executable for " + engine);
  if (engine === "firefox") {
    const home = mkdtempSync(join(tmpdir(), "tw-firefox-"));
    for (const folder of [
      "Library/Application Support/Firefox/Profiles",
      "Library/Caches/Firefox/Profiles",
      "Desktop",
      "Downloads",
    ])
      mkdirSync(join(home, folder), { recursive: true });
    return tools.firefox.launch({
      executablePath: bin,
      env: { ...process.env, HOME: home, CFFIXED_USER_HOME: home },
    });
  }
  return tools[engine].launch({ executablePath: bin });
}
export async function serve() {
  const server = spawn(
    ".venv/bin/python",
    [
      "-c",
      `
from pathlib import Path
import socket,uvicorn
from traceweld.workbench.__main__ import workstation
with socket.socket() as sock:
    sock.bind(("127.0.0.1",0))
    sock.listen()
    print(sock.getsockname()[1],flush=True)
    uvicorn.Server(uvicorn.Config(workstation(Path("apps/web/out")),proxy_headers=False,access_log=False,log_level="error")).run(sockets=[sock])
`,
    ],
    { stdio: ["ignore", "pipe", "inherit"] },
  );
  const port = await Promise.race([
    once(server.stdout, "data").then(([line]) => Number(line)),
    once(server, "exit").then(() => {
      throw Error("server exited");
    }),
  ]);
  return { origin: "http://127.0.0.1:" + port, stop: () => server.kill() };
}
