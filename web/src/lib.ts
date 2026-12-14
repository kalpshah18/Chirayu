import { useEffect, useState } from "react";

/* Artifact loader: every number on screen comes from artifacts/ via the API (PLAN §2.4). */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type Any = any;

const cache = new Map<string, Promise<Any>>();

export function loadArtifact(name: string): Promise<Any> {
  if (!cache.has(name)) {
    cache.set(
      name,
      fetch(`/api/artifacts/${name}`).then((r) => {
        if (!r.ok) throw new Error(`artifact ${name}: ${r.status}`);
        return r.json();
      }),
    );
  }
  return cache.get(name)!;
}

export function useArtifact(name: string, optional = false): { data: Any | null; error: string | null } {
  const [data, setData] = useState<Any | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    loadArtifact(name)
      .then((d) => live && setData(d))
      .catch((e) => live && !optional && setError(String(e)));
    return () => {
      live = false;
    };
  }, [name, optional]);
  return { data, error };
}

export async function post(path: string, body: unknown = {}): Promise<Any> {
  const r = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  return r.json();
}

export const COLORS = {
  cool: "#2b6cb0",
  hot: "#c53030",
  mid: "#b7791f",
  heavy: "#975a16",
  flat: "#718096",
  witness: "#dd6b20",
  light: "#cbd5e0",
};

export function archColor(id: string): string {
  return ({ light: COLORS.cool, steady: COLORS.mid, steady_heavy: COLORS.heavy, bursty: COLORS.hot } as Record<string, string>)[id] ?? COLORS.flat;
}

export const usd = (x: number, digits = 0) =>
  (x < 0 ? "−$" : "$") + Math.abs(x).toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });

export const usdM = (x: number, digits = 2) => `$${(x / 1e6).toFixed(digits)}m`;

export const pct = (x: number, digits = 1) => `${x.toFixed(digits)}%`;

export const frac = (x: number, digits = 1) => `${(100 * x).toFixed(digits)}%`;

export const num = (x: number, digits = 2) => x.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
