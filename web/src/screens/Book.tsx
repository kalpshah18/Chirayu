import { useMemo, useState } from "react";
import type { ScreenProps } from "../App";
import { Card, ErrorBox, Loading, Num, Tile } from "../components/ui";
import { archColor, COLORS, frac, num, pct, useArtifact, usd, usdM, type Any } from "../lib";

type Col = { key: string; label: string; num?: boolean };
const COLS: Col[] = [
  { key: "id", label: "Lease" },
  { key: "lessee_name", label: "Lessee" },
  { key: "archetype", label: "Archetype" },
  { key: "gsu_h", label: "GSU/h", num: true },
  { key: "mark", label: "Mark", num: true },
  { key: "ltv", label: "LTV", num: true },
  { key: "alerts", label: "Alerts" },
];

const REPORT_DATE = "2026-12-14";

function addMonths(iso: string, months: number): string {
  const d = new Date(iso + "T00:00:00Z");
  d.setUTCMonth(d.getUTCMonth() + months);
  return d.toISOString().slice(0, 10);
}

async function sha(s: string): Promise<string> {
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s));
  return Array.from(new Uint8Array(buf)).map((b) => b.toString(16).padStart(2, "0")).join("").slice(0, 16);
}

/** E6: identified-equipment register, our proposed format (IFSCA prescribes none that we know of). */
async function exportRegister(leases: Any[], flagged: Record<string, Any>) {
  const head = ["lease_id", "lessor", "lessee", "device_id_sha256_16", "sku", "site", "witness_id", "lease_start", "lease_end",
    "gsu_to_date", "last_verified_utc", "open_alerts"];
  const rows = [head.join(",")];
  for (const x of leases) {
    const start = addMonths(REPORT_DATE, -x.age);
    const alerts = [...x.alerts, ...(flagged[x.id] ? ["tamper_alarm"] : [])].join(";");
    rows.push([x.id, "GIFT IFSC lessor (synthetic)", `"${x.lessee_name}"`, await sha(`serial-${x.id}`), "H100-class",
      "synthetic", `PSU-${x.id.slice(1)}`, start, addMonths(start, x.term), x.g_to_date.toFixed(1),
      `${REPORT_DATE}T00:00:00Z`, alerts].join(","));
  }
  const blob = new Blob(["# proposed format; synthetic book\n" + rows.join("\n") + "\n"], { type: "text/csv" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "chirayu_register_proposed_format.csv";
  a.click();
  URL.revokeObjectURL(a.href);
}

export default function Book({ status }: ScreenProps) {
  const { data: book, error } = useArtifact("book.json");
  const { data: attr } = useArtifact("loss_attribution.json");
  const { data: market } = useArtifact("market.json", true);
  const [sort, setSort] = useState<{ key: string; dir: 1 | -1 }>({ key: "id", dir: 1 });
  const flagged = status?.flagged ?? {};

  const leases = useMemo(() => {
    if (!book) return [];
    const rows = book.leases.map((x: Any) =>
      flagged[x.id] ? { ...x, mark: x.mark_worst_case, ltv: x.ltv_worst_case, alerts: [...x.alerts, "tamper_alarm"], worst: true } : x,
    );
    const k = sort.key;
    return [...rows].sort((a: Any, b: Any) => {
      const va = k === "alerts" ? a.alerts.length : a[k];
      const vb = k === "alerts" ? b.alerts.length : b[k];
      return (va > vb ? 1 : va < vb ? -1 : 0) * sort.dir;
    });
  }, [book, sort, flagged]);

  if (error) return <ErrorBox error={error} />;
  if (!book) return <Loading what="book.json" />;
  const k = book.kpis;
  const share = attr?.standalone_share ?? {};
  const replayLease = book.leases.find((x: Any) => x.id === book.replay_lease_id);

  return (
    <div className="grid grid-cols-12 gap-5">
      <div className="col-span-12 grid grid-cols-6 gap-4">
        <Tile label="Leases" value={String(k.n)} src="artifacts/book.json kpis.n (synthetic book, one H100-class GPU per lease)" />
        <Tile label="Pool cost" value={usdM(k.pool_cost, 1)} src="artifacts/book.json kpis.pool_cost = 500 × $30,000 (configs/risk_params.yaml asset.cost_usd, USD.AI)" />
        <Tile label="Expected loss" value={pct(k.el_pct)} sub={usd(k.el)} src="artifacts/book.json kpis.el_pct: mean pool loss / pool cost, 20,000 paths" />
        <Tile label="VaR 99%" value={pct(k.var99_pct)} sub={usd(k.var99)} src="artifacts/book.json kpis.var99_pct: 99th percentile of pool loss / pool cost" />
        <Tile label="CVaR 99%" value={pct(k.cvar99_pct)} sub={usd(k.cvar99)} src="artifacts/book.json kpis.cvar99_pct: mean loss beyond VaR99 / pool cost" />
        <Tile label="Weighted LTV" value={frac(k.wltv)} sub={`senior advance ${frac(k.advance)}`} src="artifacts/book.json kpis.wltv = Σ senior loan / Σ condition-adjusted mark; advance = 1 − CE at π = 0.5%" />
      </div>

      <Card title="Where the tail comes from" className="col-span-7"
        right={<span className="text-base text-muted">stand-alone VaR99 share</span>}>
        <div className="flex h-14 w-full overflow-hidden rounded-lg" data-testid="tail-bar">
          {[
            ["market", "Market", COLORS.flat, "futures take this slice (once approved)"],
            ["condition", "Condition", COLORS.cool, "Chirayu takes this slice"],
            ["default", "Default", COLORS.hot, "credit enhancement covers the rest"],
          ].map(([key, label, color]) => (
            <div key={key} style={{ width: `${100 * (share[key] ?? 0)}%`, background: color }}
              className="flex items-center justify-center text-lg font-semibold text-white">
              {(share[key] ?? 0) > 0.06 && (
                <Num src={`artifacts/loss_attribution.json standalone_share.${key} (${attr?.method ?? ""})`}>
                  {label} {frac(share[key] ?? 0, 0)}
                </Num>
              )}
            </div>
          ))}
        </div>
        <div className="mt-3 grid grid-cols-3 gap-3 text-base text-muted">
          <div><span className="font-semibold text-ink">Market</span>: futures take this slice once the CFTC approves them</div>
          <div><span className="font-semibold text-cool">Condition</span>: Chirayu prices and meters this slice ({frac(share.condition ?? 0, 0)})</div>
          <div><span className="font-semibold text-hot">Default</span>: credit enhancement covers the rest</div>
        </div>
      </Card>

      <Card title="Market" className="col-span-5">
        <p className="text-lg">
          <Num src="PLAN §2.4 / Appendix A: CME (Silicon Data index) and ICE (Ornn index) compute futures are announced and awaiting CFTC approval; CME's launch date is TBD">
            GPU compute futures (CME · Silicon Data, ICE · Ornn): announced, awaiting CFTC approval.
          </Num>
        </p>
        {market ? (
          <div className="mt-3 text-lg">
            <p>
              India median H100 on-demand list price{" "}
              <Num src={`artifacts/market.json india.median_inr_per_gpu_hr = ₹${market.india.median_inr_per_gpu_hr} over ${market.india.n_providers} providers (${market.india.providers.map((x: Any) => x.provider).join(", ")}), accessed ${market.date}; RBI/FBIL ₹${market.fx.inr_per_usd}/USD`}>{usd(market.india.median_usd_per_gpu_hr, 2)}/GPU-hr</Num>{" "}
              vs US index{" "}
              <Num src={`artifacts/market.json us_index: ${market.us_index.name}, ${market.us_index.date}`}>{usd(market.us_index.usd_per_gpu_hr, 2)}</Num>: basis{" "}
              <Num src="artifacts/market.json basis_pct (list prices vs a market index, one date: a snapshot, not a time series)">{market.basis_pct > 0 ? "+" : ""}{market.basis_pct.toFixed(0)}%</Num>.
            </p>
            <p className="mt-2 text-base text-muted">
              <Num src={`artifacts/market.json hedge.why_no_ratio: ${market.hedge.why_no_ratio}`}>Hedge: h* = ρσ_V/σ_F, ready for listing; awaiting CFTC approval.</Num>{" "}
              List prices, not transacted rents.
            </p>
          </div>
        ) : (
          <p className="mt-3 text-base text-muted">India basis snapshot: not built (C7).</p>
        )}
        {replayLease && (
          <p className="mt-3 text-base text-muted">
            Lease {replayLease.id} is the live replay device (screen 4): its mark switches to worst case on a tamper alarm.
          </p>
        )}
      </Card>

      <Card className="col-span-12" title="Leases"
        right={
          <button data-testid="export-register" onClick={() => exportRegister(book.leases, flagged)}
            className="rounded-lg bg-ink px-4 py-2 text-base text-white">
            Export identified-equipment register (proposed format)
          </button>
        }>
        <div className="max-h-[440px] overflow-y-auto">
          <table className="w-full text-base">
            <thead className="sticky top-0 bg-white">
              <tr className="border-b border-line text-left">
                {COLS.map((c) => (
                  <th key={c.key} className={`cursor-pointer py-2 pr-4 font-semibold ${c.num ? "text-right" : ""}`}
                    onClick={() => setSort((s) => ({ key: c.key, dir: s.key === c.key ? (-s.dir as 1 | -1) : 1 }))}>
                    {c.label} {sort.key === c.key ? (sort.dir === 1 ? "▲" : "▼") : ""}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {leases.map((x: Any) => (
                <tr key={x.id} data-testid={`lease-${x.id}`}
                  className={`border-b border-line/60 ${x.worst ? "bg-red-50" : x.id === book.replay_lease_id ? "bg-blue-50/50" : ""}`}>
                  <td className="py-1.5 pr-4 font-mono">{x.id}</td>
                  <td className="py-1.5 pr-4">{x.lessee_name}</td>
                  <td className="py-1.5 pr-4"><span style={{ color: archColor(x.archetype) }} className="font-medium">{x.archetype}</span></td>
                  <td className="py-1.5 pr-4 text-right"><Num src={`book.json leases[${x.id}].gsu_h: metered H100-equivalent GSU/h to date`}>{num(x.gsu_h)}</Num></td>
                  <td className="py-1.5 pr-4 text-right">
                    <Num src={x.worst ? "book.json mark_worst_case: archetype p95 GSU/h since start (tamper alarm)" : "book.json mark: E[value | metered GSU] at today's index"}>
                      {usd(x.mark)}{x.worst ? " (worst case)" : ""}
                    </Num>
                  </td>
                  <td className="py-1.5 pr-4 text-right"><Num src="book.json ltv = senior loan / mark">{frac(x.ltv, 0)}</Num></td>
                  <td className={`py-1.5 pr-4 ${x.alerts.length ? "text-hot" : "text-muted"}`}>{x.alerts.join(", ") || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
