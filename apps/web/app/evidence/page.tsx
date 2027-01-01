"use client";
import { useState, useRef, useLayoutEffect, useCallback } from "react";
import {
  Activity,
  BookOpen,
  ArrowRight,
  Download,
  FolderOpen,
  PanelLeft,
  SunMoon,
  Unplug,
  X,
  ChevronRight,
  FileSearch,
} from "lucide-react";
import { Checkout } from "./checkout";
import { LocalEvidence } from "./local";
import { preview, open, start, demos, Diagnostic, download } from "./client";
import type { Session } from "./contracts";
import { cases, summary } from "./model";
import { move } from "./plot";
import { inspect } from "./inspector";
import "./evidence.css";
type Source = number | File | "demo" | "startup";
const steps = [
  "Inspect both findings and their independent witnesses.",
  "Follow the broken sequence and compare the learned filter.",
  preview
    ? "Inspect a prerecorded trace. Timing alone cannot establish a cause."
    : "Explore a locally timed trace with no mechanism claim.",
];
export default function Page() {
  const [session, setSession] = useState<Session>();
  const [local, remember] = useState<Session>();
  const [mode, setMode] = useState(0);
  const [waiting, setWaiting] = useState(true);
  const [error, setError] = useState("");
  const [guide, step] = useState(-1);
  const [rail, toggle] = useState(false);
  const file = useRef<HTMLInputElement>(null);
  const controller = useRef<AbortController | null>(null);
  const menu = useRef<HTMLButtonElement>(null);
  const exportDialog = useRef<HTMLDialogElement>(null);
  const index = session?.type === "checkout" ? session.index : null;
  const active = local && local === session;
  const cancel = useCallback(() => {
    controller.current?.abort();
    controller.current = null;
    setWaiting(false);
  }, []);
  const load = useCallback(async (source: Source) => {
    controller.current?.abort();
    const next = new AbortController();
    controller.current = next;
    setWaiting(true);
    setError("");
    const timeout = setTimeout(() => next.abort(), 10000);
    try {
      const result = await (typeof source === "number"
        ? demos(source, next.signal)
        : source === "startup"
          ? start(next.signal)
          : open(source === "demo" ? null : source, next.signal));
      if (controller.current !== next) return;
      if (next.signal.aborted) throw new Error();
      if (result.type === "trace" || result.index === null) remember(result);
      setSession(result);
      setMode(result.type === "checkout" ? result.selected : 0);
      document.querySelector(".content")?.scrollTo(0, 0);
      document.querySelector(".workspace")?.scrollTo(0, 0);
    } catch (e) {
      if (controller.current === next)
        setError(
          next.signal.aborted
            ? "Request timed out. Retry the investigation."
            : e instanceof Diagnostic
              ? e.message
              : "Unable to validate evidence. Check the local workstation and file version.",
        );
    } finally {
      clearTimeout(timeout);
      if (controller.current === next) {
        setWaiting(false);
        controller.current = null;
      }
    }
  }, []);
  useLayoutEffect(() => {
    // CSS zoom and viewport zoom can expose different media widths.
    const layout = () => {
      const width = document.body.offsetWidth;
      for (const boundary of [1180, 980, 680, 350])
        document.body.toggleAttribute(
          "data-below-" + boundary,
          width <= boundary,
        );
    };
    const resize = new ResizeObserver(layout);
    layout();
    resize.observe(document.body);
    window.addEventListener("resize", layout);
    const init = setTimeout(() => void load("startup"), 0);
    function clear() {
      cancel();
      remember(undefined);
      setSession(undefined);
      step(-1);
    }
    window.addEventListener("pagehide", clear);
    return () => {
      resize.disconnect();
      window.removeEventListener("resize", layout);
      clearTimeout(init);
      controller.current?.abort();
      controller.current = null;
      window.removeEventListener("pagehide", clear);
    };
  }, [load, cancel]);
  function closeRail() {
    if (rail) {
      toggle(false);
      menu.current?.focus();
    }
  }
  function visit(i: number) {
    closeRail();
    step(-1);
    void load(i);
  }
  function guided(i: number) {
    step(i);
    if (i >= 0) void load(i === 0 ? 2 : i === 1 ? 12 : "demo");
  }
  function save(full: boolean) {
    if (!session) return;
    const raw = session.type === "trace" ? session.raw : session.raw[mode];
    download(
      full ? raw : JSON.stringify(summary(session, mode), null, 2),
      !full
        ? "traceweld-summary.json"
        : index === null
          ? "traceweld.bundle.json"
          : "traceweld-replay.json",
    );
    exportDialog.current?.close();
  }
  return (
    <div
      className="shell"
      onKeyDown={(e) => {
        if (e.key === "Escape") closeRail();
      }}
    >
      <header>
        <button
          className="railToggle icon"
          aria-label="Investigations"
          aria-expanded={rail}
          ref={menu}
          onClick={() => toggle(!rail)}
        >
          <PanelLeft />
        </button>
        <div className="brand">
          <Activity />
          {preview ? "Read-only demo" : "Traceweld"}
        </div>
        <span className="offline">
          <Unplug />
          {preview ? "Prerecorded · Read-only" : "Offline"}
        </span>
        <div className="actions">
          <button
            className="guideButton"
            aria-label="Guided tour"
            onClick={() => guided(0)}
          >
            <BookOpen />
            <span>Guided tour</span>
          </button>
          <button
            aria-label="Toggle theme"
            className="icon"
            onClick={() => {
              const d = document.documentElement.dataset;
              d.theme = d.theme === "dark" ? "light" : "dark";
            }}
          >
            <SunMoon />
          </button>
          {preview ? (
            <a className="home" href="/traceweld/">
              Overview
            </a>
          ) : (
            <>
              <input
                ref={file}
                hidden
                type="file"
                aria-label="Local JSON"
                accept=".json,application/json"
                onChange={(e) => {
                  const chosen = e.target.files?.[0];
                  e.target.value = "";
                  if (chosen) {
                    step(-1);
                    void load(chosen);
                  }
                }}
              />
              <button
                className="open"
                aria-label="Open file"
                title="OTLP or checkout JSON up to 1 MiB, bundle up to 4 MiB"
                onClick={() => file.current?.click()}
              >
                <FolderOpen />
                <span>Open file</span>
              </button>
              <button
                className="primary"
                aria-label="Export"
                disabled={waiting || !session}
                onClick={() => exportDialog.current?.showModal()}
              >
                <Download />
                <span>Export</span>
              </button>
            </>
          )}
        </div>
      </header>
      {rail && (
        <button
          className="shade"
          aria-label="Close investigations"
          onClick={closeRail}
        />
      )}
      <nav
        className={"rail" + (rail ? " opened" : "")}
        aria-label="Investigations"
      >
        {local && (
          <div className="source">
            <button
              aria-pressed={!!active}
              onClick={() => {
                cancel();
                closeRail();
                setError("");
                step(-1);
                setSession(local);
                setMode(local.type === "checkout" ? local.selected : 0);
              }}
            >
              {preview ? "Recorded trace" : "Local bundle"}
            </button>
            {!preview && (
              <button
                aria-label="Clear local evidence"
                title="Clear local evidence"
                onClick={() => {
                  cancel();
                  remember(undefined);
                  setSession(undefined);
                  visit(2);
                }}
              >
                <X />
              </button>
            )}
          </div>
        )}
        <button className="railTitle" onClick={() => visit(2)}>
          Synthetic replays <span aria-hidden>18</span>
        </button>
        <ol onKeyDown={move}>
          {cases.map((item, i) => (
            <li key={item}>
              <button
                aria-current={index === i ? "true" : undefined}
                onClick={() => visit(i)}
              >
                <span>{String(i + 1).padStart(2, "0")}</span>
                {item}
                {index === i && <ChevronRight />}
              </button>
            </li>
          ))}
        </ol>
        <p>
          Traceweld · 0.2.0
          <br />
          Synthetic development cases
        </p>
      </nav>
      <main>
        <span className="srOnly" role="status">
          {!waiting && session
            ? index === null
              ? "Trace loaded"
              : cases[index] + " loaded"
            : ""}
        </span>
        {guide >= 0 && (
          <div className="guide">
            <b aria-live="polite">{guide + 1} / 3</b>
            <span>{steps[guide]}</span>
            <button
              className="link"
              disabled={waiting}
              onClick={() => guided(guide === 2 ? -1 : guide + 1)}
            >
              {guide === 2 ? "Finish" : "Next"}
              <ArrowRight />
            </button>
            <button aria-label="Exit tour" onClick={() => step(-1)}>
              <X />
            </button>
          </div>
        )}
        {waiting && (
          <div className="message" role="status">
            Validating evidence…<button onClick={cancel}>Cancel</button>
          </div>
        )}
        {error && (
          <div className="message" role="alert">
            {error}
            <button onClick={() => setError("")}>Dismiss</button>
          </div>
        )}
        {!session && !waiting && (
          <section className="empty">
            <h1>No investigation selected</h1>
            <button className="link" onClick={() => visit(2)}>
              Load synthetic replay
            </button>
          </section>
        )}
        {session && (
          <div className="workspace" inert={waiting}>
            {session.type === "trace" ? (
              <LocalEvidence
                key={session.trace.content_sha256}
                trace={session.trace}
              />
            ) : (
              <Checkout
                key={session.runs[mode].report.snapshot}
                session={session}
                mode={mode}
                change={setMode}
              />
            )}
            <button className="narrow inspectButton" onClick={inspect}>
              <FileSearch />
              Evidence inspector
            </button>
          </div>
        )}
      </main>
      {!preview && (
        <dialog ref={exportDialog} aria-label="Export evidence">
          <button
            className="close"
            onClick={() => exportDialog.current?.close()}
            aria-label="Close export"
          >
            <X />
          </button>
          <h2>Export evidence</h2>
          <p>
            Share a summary with measured timings, limitations and masked
            references. Review linkable IDs before sharing.
          </p>
          <button className="link" onClick={() => save(false)}>
            Download summary
          </button>
          <p>
            Keep the full packet local. Reopen it with Open file to reproduce
            this exact mode and snapshot.
          </p>
          <button className="primary" onClick={() => save(true)}>
            {index === null ? "Export bundle" : "Export replay"}
          </button>
        </dialog>
      )}
    </div>
  );
}
