import {
  ensure,
  modes,
  packets,
  problem,
  openResponse,
  synthetic,
  type Session,
} from "./contracts";
const api = "/api/engineering/";
const pin = process.env.NEXT_PUBLIC_TW_RECORDINGS;
export const preview = !!pin;
async function recording(key: string, signal: AbortSignal): Promise<string[]> {
  const url = "/traceweld/recordings/";
  async function verified(name: string, expected: string) {
    const response = await fetch(url + name, { signal, cache: "no-store" });
    ensure(response.ok);
    const raw = await response.arrayBuffer();
    const hash = await crypto.subtle.digest("SHA-256", raw);
    ensure(
      Array.from(new Uint8Array(hash), (n) =>
        n.toString(16).padStart(2, "0"),
      ).join("") === expected,
    );
    return JSON.parse(new TextDecoder().decode(raw));
  }
  ensure(pin);
  const manifest = await verified("index.json", pin);
  ensure(manifest.version === "public-1" && manifest.files[key]);
  const raw = await verified(key + ".json", manifest.files[key]);
  ensure(Array.isArray(raw) && raw.every((x) => typeof x === "string"));
  return raw;
}
export class Diagnostic extends Error {}
export async function demos(index: number, signal: AbortSignal, selected = 0) {
  if (preview)
    return synthetic(await recording(String(index), signal), index, selected);
  const raw = await Promise.all(
    modes.map(async (m) => {
      const response = await fetch(api + "replay/" + index + "?mode=" + m, {
        signal,
        cache: "no-store",
      });
      ensure(
        response.ok &&
          response.headers.get("x-traceweld-schema") === "replay-1" &&
          response.headers.get("content-type")?.startsWith("application/json"),
      );
      return response.text();
    }),
  );
  return synthetic(raw, index, selected);
}
export async function open(
  file: Blob | null,
  signal: AbortSignal,
  bundle = false,
): Promise<Session> {
  if (preview) {
    ensure(!file);
    return packets(await recording("trace", signal), null);
  }
  if (file && file.size > 4194304)
    throw new Diagnostic("File exceeds 4 MiB. Use one bounded export.");
  const kind = !file
    ? "demo"
    : bundle || file.size > 1048576
      ? "bundle"
      : "json";
  const r = await fetch(api + "open", {
    method: "POST",
    cache: "no-store",
    signal,
    headers: { "Content-Type": "application/json", "X-Traceweld-File": kind },
    body: file,
  });
  if (!r.ok) {
    const issue = problem.safeParse(await r.json());
    throw new Diagnostic(issue.success ? issue.data.error : "Import rejected.");
  }
  const result = openResponse.parse(await r.json());
  return "index" in result
    ? demos(result.index, signal, modes.indexOf(result.selected))
    : packets(result.packets, result.selected);
}
export async function start(signal: AbortSignal) {
  if (preview) {
    const route = location.hash.slice(1);
    if (route === "trace") return open(null, signal);
    return demos(route === "gap" ? 12 : route === "conflict" ? 14 : 2, signal);
  }
  const r = await fetch(api + "bundle", { signal, cache: "no-store" });
  if (r.status === 204) return demos(2, signal);
  ensure(r.ok);
  return open(await r.blob(), signal, true);
}
export function download(text: string, file: string) {
  const link = document.createElement("a");
  const url = URL.createObjectURL(
    new Blob([text], { type: "application/json" }),
  );
  link.href = url;
  link.download = file;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
