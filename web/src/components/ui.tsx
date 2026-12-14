import type { ReactNode } from "react";

/** A number with its source in a hover tooltip (artifact key or citation). */
export function Num({ children, src, className = "" }: { children: ReactNode; src: string; className?: string }) {
  return (
    <span className={`tip ${className}`} data-src={src}>
      {children}
    </span>
  );
}

export function Tile({ label, value, src, sub, tone }: { label: string; value: string; src: string; sub?: ReactNode; tone?: string }) {
  return (
    <div className="rounded-xl bg-white p-5 shadow-sm ring-1 ring-line">
      <div className="text-base font-medium uppercase tracking-wide text-muted">{label}</div>
      <div className="mt-1 text-[40px] font-semibold leading-tight" style={tone ? { color: tone } : undefined}>
        <Num src={src}>{value}</Num>
      </div>
      {sub && <div className="mt-1 text-base text-muted">{sub}</div>}
    </div>
  );
}

export function Card({ title, children, right, className = "" }: { title?: ReactNode; children: ReactNode; right?: ReactNode; className?: string }) {
  return (
    <section className={`rounded-xl bg-white p-5 shadow-sm ring-1 ring-line ${className}`}>
      {(title || right) && (
        <div className="mb-3 flex items-baseline justify-between gap-4">
          {title && <h2 className="text-xl font-semibold">{title}</h2>}
          {right}
        </div>
      )}
      {children}
    </section>
  );
}

export function Loading({ what }: { what: string }) {
  return <div className="p-10 text-xl text-muted">Loading {what}…</div>;
}

export function ErrorBox({ error }: { error: string }) {
  return (
    <div className="m-6 rounded-xl bg-red-50 p-6 text-lg text-hot ring-1 ring-red-200">
      {error}. Run <code>make finale</code> to build the artifacts.
    </div>
  );
}

export function Key({ k }: { k: string }) {
  return <kbd className="rounded border border-line bg-paper px-1.5 py-0.5 font-mono text-base text-muted">{k}</kbd>;
}
