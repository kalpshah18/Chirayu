import { useCallback, useEffect, useState } from "react";
import { Key } from "./components/ui";
import { post, useArtifact } from "./lib";
import Book from "./screens/Book";
import Price from "./screens/Price";
import Trust from "./screens/Trust";
import Value from "./screens/Value";

const SCREENS = [
  { key: "1", id: "book", title: "Book" },
  { key: "2", id: "price", title: "Price a lease" },
  { key: "3", id: "value", title: "What the data is worth" },
  { key: "4", id: "trust", title: "Why you can believe it" },
] as const;

export type ReplayStatus = { tick: number; alarm_latched: boolean; flagged: Record<string, { since_tick: number; reason: string }> };

export default function App() {
  const [screen, setScreen] = useState(0);
  const [toast, setToast] = useState<string | null>(null);
  const [status, setStatus] = useState<ReplayStatus | null>(null);
  const meta = useArtifact("meta.json", true).data;
  const book = useArtifact("book.json", true).data;
  const runId: string = meta?.run_id ?? book?.meta?.run_id ?? "…";

  const flash = useCallback((msg: string) => {
    setToast(msg);
    window.setTimeout(() => setToast(null), 2500);
  }, []);

  const inject = useCallback(async () => {
    await post("/api/replay/inject", { kind: "underreport_load", severity: 0.8 });
    flash("Injected: the lessee now under-reports GPU power by 20%");
  }, [flash]);

  const reset = useCallback(async () => {
    await post("/api/replay/reset");
    flash("Reset: attack cleared, alarm and lease flag cleared");
  }, [flash]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLSelectElement || e.metaKey || e.ctrlKey || e.altKey) return;
      const i = SCREENS.findIndex((s) => s.key === e.key);
      if (i >= 0) setScreen(i);
      else if (e.key === "i") inject();
      else if (e.key === "r") reset();
      else if (e.key === "f") {
        if (document.fullscreenElement) document.exitFullscreen();
        else document.documentElement.requestFullscreen?.().catch(() => undefined);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [inject, reset]);

  // The Book screen shows L0142 switching to worst case when the replay alarm fires.
  useEffect(() => {
    let live = true;
    const poll = async () => {
      try {
        const r = await fetch("/api/replay/status");
        if (r.ok && live) setStatus(await r.json());
      } catch {
        /* the API may still be starting */
      }
    };
    poll();
    const t = window.setInterval(poll, 1000);
    return () => {
      live = false;
      window.clearInterval(t);
    };
  }, []);

  const Screen = [Book, Price, Value, Trust][screen];
  return (
    <div className="flex min-h-screen flex-col">
      <header className="flex items-center gap-6 border-b border-line bg-white px-8 py-3">
        <div className="text-2xl font-bold tracking-tight">
          Chirayu <span className="text-base font-normal text-muted">maintenance reserves for GPU leasing</span>
        </div>
        <nav className="ml-auto flex gap-2" aria-label="screens">
          {SCREENS.map((s, i) => (
            <button
              key={s.id}
              data-testid={`nav-${s.id}`}
              onClick={() => setScreen(i)}
              className={`rounded-lg px-4 py-2 text-lg ${i === screen ? "bg-ink text-white" : "text-muted hover:bg-paper"}`}
            >
              <span className="mr-2 opacity-70">{s.key}</span>
              {s.title}
            </button>
          ))}
        </nav>
      </header>
      <main className="flex-1 px-8 py-6" data-testid={`screen-${SCREENS[screen].id}`}>
        <Screen status={status} onInject={inject} onReset={reset} />
      </main>
      {toast && (
        <div className="fixed bottom-16 left-1/2 -translate-x-1/2 rounded-lg bg-ink px-5 py-3 text-lg text-white shadow-lg">{toast}</div>
      )}
      <footer className="flex items-center gap-4 border-t border-line bg-white px-8 py-2 text-base text-muted">
        <span data-testid="footer">Synthetic book · real traces · run_id {runId}</span>
        <span className="ml-auto flex items-center gap-2">
          <Key k="1" />–<Key k="4" /> screens · <Key k="i" /> inject spoof · <Key k="r" /> reset · <Key k="f" /> full screen
        </span>
      </footer>
    </div>
  );
}

export type ScreenProps = { status: ReplayStatus | null; onInject: () => void; onReset: () => void };
