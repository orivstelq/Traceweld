import { useRef, useEffect, type ReactNode } from "react";
import { FileSearch, X } from "lucide-react";
export function Inspector({ children }: { children: ReactNode }) {
  const panel = useRef<HTMLElement>(null);
  useEffect(() => {
    const resize = () => {
      if (
        panel.current?.dataset.open &&
        !document.querySelector<HTMLElement>(".narrow.inspectButton")
          ?.offsetWidth
      )
        closeInspector();
    };
    window.addEventListener("resize", resize);
    return () => {
      window.removeEventListener("resize", resize);
      prior = null;
      restore();
    };
  }, []);
  return (
    <aside
      className="inspector"
      aria-label="Evidence inspector"
      ref={panel}
      tabIndex={-1}
      onKeyDown={(e) => {
        if (e.key === "Escape") closeInspector();
      }}
    >
      <div className="panelTitle">
        <FileSearch />
        Evidence inspector
        <button
          aria-label="Close inspector"
          className="narrow"
          onClick={closeInspector}
        >
          <X />
        </button>
      </div>
      {children}
    </aside>
  );
}
let prior: HTMLElement | null = null;
export function inspect() {
  const el = document.querySelector<HTMLElement>(".inspector");
  if (!el) return;
  if (!el.contains(document.activeElement))
    prior = document.activeElement as HTMLElement;

  el.scrollTop = 0;
  if (
    document.querySelector<HTMLElement>(".narrow.inspectButton")?.offsetWidth
  ) {
    el.dataset.open = "yes";
    document
      .querySelectorAll<HTMLElement>(
        "header, .rail, .content, .guide, .narrow.inspectButton",
      )
      .forEach((x) => {
        x.dataset.modalInert = "yes";
        x.inert = true;
      });
    el.focus();
  }
}
function restore() {
  document.querySelectorAll<HTMLElement>("[data-modal-inert]").forEach((x) => {
    delete x.dataset.modalInert;
    x.inert = false;
  });
}
function closeInspector() {
  document
    .querySelector<HTMLElement>(".inspector")
    ?.removeAttribute("data-open");
  restore();
  if (prior?.isConnected) prior.focus();
  else document.querySelector<HTMLElement>(".inspectButton")?.focus();
  prior = null;
}
export function Refs({
  name,
  ids,
  pick,
  focus,
}: {
  name: string;
  ids: string[];
  pick: (s: string) => void;
  focus: string;
}) {
  if (!ids.length) return null;
  return (
    <div className="binding">
      <h3>
        {name} · {ids.length}
      </h3>
      <div className="refs">
        {ids.map((id) => (
          <button
            key={id}
            title={id}
            aria-label={id.slice(0, 8) + " ↗ " + name + " " + id}
            aria-pressed={focus === id}
            onClick={() => pick(id)}
          >
            {id.slice(0, 8)} ↗
          </button>
        ))}
      </div>
    </div>
  );
}
