import { useEffect, useRef, useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis } from "recharts";
import type { ScreenProps } from "../App";
import { Card, ErrorBox, Key, Loading, Num } from "../components/ui";
import { COLORS, frac, num, useArtifact, usd, type Any } from "../lib";

type Tick = Any;
const WINDOW = 90;

const SHORT: Record<string, string> = {
  "underreport_load k=0.9": "power −10%", "underreport_load k=0.8": "power −20%", "underreport_load k=0.6": "power −40%",
  "underreport_heat -3C": "temp −3 °C", "underreport_heat -5C": "temp −5 °C", "underreport_heat -10C": "temp −10 °C",
  "consistent_fake k=0.8": "fake both", drop_data: "drop data", replay: "replay", swap_identity: "swap card",
};

const PLAIN: Record<string, string> = {
  "underreport_load k=0.9": "Reports 10% less GPU power",
  "underreport_load k=0.8": "Reports 20% less GPU power",
  "underreport_load k=0.6": "Reports 40% less GPU power",
  "underreport_heat -3C": "Reports temperatures 3 °C cooler",
  "underreport_heat -5C": "Reports temperatures 5 °C cooler",
  "underreport_heat -10C": "Reports temperatures 10 °C cooler",
  "consistent_fake k=0.8": "Fakes power and temperature together (−20%)",
  drop_data: "Stops sending data for 6 hours",
  replay: "Replays old, cooler records",
  swap_identity: "Swaps in another card's stream",
};

function Live({ onInject, onReset }: { onInject: () => void; onReset: () => void }) {
  const [ticks, setTicks] = useState<Tick[]>([]);
  const [info, setInfo] = useState<Any | null>(null);
  const last = useRef<Tick | null>(null);

  useEffect(() => {
    fetch("/api/replay/info").then((r) => r.json()).then(setInfo).catch(() => undefined);
    const es = new EventSource("/api/replay/stream?speed=60");
    es.addEventListener("tick", (e) => {
      const t = JSON.parse((e as MessageEvent).data);
      last.current = t;
      setTicks((xs) => [...xs.slice(-(WINDOW - 1)), t]);
    });
    return () => es.close();
  }, []);

  const t = ticks[ticks.length - 1];
  const data = ticks.map((x) => ({
    tick: x.tick,
    reported: x.reported_gpu_w,
    witness: x.witness_psu_w,
    predicted: x.predicted_psu_w,
    cusum: x.cusum,
  }));
  return (
    <div className="grid grid-cols-12 gap-5">
      <div className="col-span-12 flex items-center gap-4">
        <div className="text-lg text-muted">
          {info ? (
            <Num src={`demo/replay_window.json: ${info.source}; picked so that a 20% under-report alarms in ${info.test_delays_min.join("/")} machine-minutes`}>
              Real Summit node {info.node}, {String(info.start_time).slice(0, 16)}, {info.length_min}-minute busy window at {frac(info.load_frac_mean, 0)} load, replayed at 60×
            </Num>
          ) : "connecting…"}
        </div>
        <div className="ml-auto flex gap-3">
          <button onClick={onInject} data-testid="inject" className="rounded-lg bg-hot px-4 py-2 text-lg text-white">Inject 20% under-report <Key k="i" /></button>
          <button onClick={onReset} data-testid="reset" className="rounded-lg bg-white px-4 py-2 text-lg ring-1 ring-line">Reset <Key k="r" /></button>
        </div>
      </div>

      {t?.alarm_latched ? (
        <div data-testid="alarm-banner" className="col-span-12 rounded-xl bg-hot px-6 py-4 text-[32px] font-semibold text-white">
          ALARM: report ≠ witness{t.alarm_delay_ticks ? ` · caught in ${t.alarm_delay_ticks} machine-minutes` : ""} · {info?.lease_id ?? "L0142"} billed at worst case
        </div>
      ) : (
        <div className="col-span-12 rounded-xl bg-white px-6 py-4 text-2xl text-muted ring-1 ring-line">
          {t?.attack ? "Attack running: watching the witness…" : "Honest: reported power matches the witness"}
        </div>
      )}

      <Card title="GPU power the lessee reports vs the witness it does not control" className="col-span-8">
        <div className="h-72">
          <ResponsiveContainer>
            <LineChart data={data} margin={{ top: 5, right: 20, bottom: 5, left: 10 }}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="tick" tickFormatter={(v) => `${v}m`} />
              <YAxis tickFormatter={(v) => `${v} W`} width={80} domain={["auto", "auto"]} />
              <Tooltip formatter={(v: number, n: string) => [`${num(v, 0)} W`, n]} />
              <Legend verticalAlign="top" />
              <Line dataKey="reported" name="reported GPU power (lessee's server)" stroke={COLORS.cool} dot={false} strokeWidth={3} isAnimationActive={false} />
              <Line dataKey="witness" name="witness: power supply" stroke={COLORS.witness} dot={false} strokeWidth={3} isAnimationActive={false} />
              <Line dataKey="predicted" name="supply predicted from reported" stroke={COLORS.cool} strokeDasharray="6 4" dot={false} strokeWidth={2} isAnimationActive={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </Card>
      <Card title="CUSUM vs threshold" className="col-span-4">
        <div className="h-72">
          <ResponsiveContainer>
            <LineChart data={data} margin={{ top: 5, right: 10, bottom: 5, left: 0 }}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="tick" tickFormatter={(v) => `${v}m`} />
              <YAxis width={40} domain={[0, Math.max(4, (t?.h ?? 3) + 1)]} />
              <ReferenceLine y={t?.h ?? 3} stroke={COLORS.hot} strokeDasharray="6 4" strokeWidth={2} label={{ value: `h = ${t?.h ?? 3}`, position: "insideTopRight", fill: COLORS.hot, fontSize: 16 }} />
              <Line dataKey="cusum" stroke="#1a202c" dot={false} strokeWidth={3} isAnimationActive={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
        <div className="text-base text-muted">z = (witness − predicted) / σ: <Num src="api/replay.py tick z">{t?.z == null ? "—" : num(t.z, 2)}</Num></div>
      </Card>

      <div className="col-span-12 grid grid-cols-4 gap-4">
        {[
          ["GSU true", t?.gsu_true, "H100-equivalent GSU per GPU accrued on the true trace (B2 bridge)"],
          ["GSU reported", t?.gsu_reported, "GSU computed from what the lessee reports"],
          ["GSU billed", t?.gsu_billed, "reported, or the archetype's p95 rate after an alarm (contract rule 1)"],
          ["$ hidden so far", t?.usd_hidden, "r × (true − billed) GSU; the base reserve rate from economics.json"],
        ].map(([label, v, src]) => (
          <div key={label as string} className="rounded-xl bg-white p-4 ring-1 ring-line">
            <div className="text-base uppercase tracking-wide text-muted">{label as string}</div>
            <div className="text-[32px] font-semibold">
              <Num src={src as string}>{v == null ? "—" : label === "$ hidden so far" ? usd(v as number, 3) : num(v as number, 2)}</Num>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function Fleet() {
  const { data: s, error } = useArtifact("tamper/summary.json");
  const { data: roc } = useArtifact("tamper/roc.json");
  const { data: econ } = useArtifact("tamper/economics.json");
  const { data: rules } = useArtifact("tamper/rules.json");
  const { data: thermal } = useArtifact("tamper/thermal.json", true);
  if (error) return <ErrorBox error={error} />;
  if (!s || !roc || !econ || !rules) return <Loading what="tamper artifacts" />;
  const ref = econ.headline_reference;
  const money = econ.by_attack.map((e: Any) => ({ name: SHORT[e.label] ?? e.label, median: e[ref].usd_median, p95: e[ref].usd_p95 }));
  const dh = econ.delay_histogram;
  const delays = dh.edges_min.slice(0, -1).map((x: number, i: number) => ({
    x,
    "−40%": dh.by_attack["underreport_load k=0.6"].counts[i],
    "−20%": dh.by_attack["underreport_load k=0.8"].counts[i],
    "−10%": dh.by_attack["underreport_load k=0.9"].counts[i],
  })).filter((d: Any) => d.x <= 180);
  const rocPts = roc.points.map((p: Any) => ({ far: p.far, tpr: 100 * p.tpr, h: p.h }));
  return (
    <div className="grid grid-cols-12 gap-5">
      <Card className="col-span-7" title={`Detection on ${s.n_nodes_heldout} held-out real Summit nodes`}
        right={<span className="text-lg">
          false alarms{" "}
          <Num src={`artifacts/tamper/summary.json far_per_1000_node_days: ${s.clean_episodes_heldout} episodes in ${num(s.clean_node_days_heldout, 0)} clean held-out node-days (target ${s.far_target_per_1000_node_days}; tuning ${num(s.far_tuning_per_1000_node_days, 1)})`}>
            {num(s.far_per_1000_node_days, 1)} per 1,000 node-days
          </Num></span>}>
        <table className="w-full text-base">
          <thead>
            <tr className="border-b border-line text-left"><th className="py-1.5">The lessee…</th><th className="text-right">≤ 10 min</th><th className="text-right">≤ 1 h</th><th className="text-right">≤ 6 h</th><th className="text-right">median delay</th><th className="pl-4">caught by</th></tr>
          </thead>
          <tbody>
            {s.by_attack.map((a: Any) => (
              <tr key={a.label} className="border-b border-line/60">
                <td className="py-1">{PLAIN[a.label] ?? a.label}</td>
                <td className="pl-3 text-right"><Num src={`summary.json by_attack[${a.label}].det_10m`}>{frac(a.det_10m, 0)}</Num></td>
                <td className="pl-3 text-right"><Num src={`summary.json by_attack[${a.label}].det_1h`}>{frac(a.det_1h, 0)}</Num></td>
                <td className="pl-3 text-right font-semibold"><Num src={`summary.json by_attack[${a.label}].det_window (${a.n_events} events)`}>{frac(a.det_window, 0)}</Num></td>
                <td className="pl-3 text-right">{a.det_window > 0.05 ? `${num(a.median_delay_min, 0)} min` : "—"}</td>
                <td className="pl-4 text-muted">{a.kind === "underreport_heat" ? "billing temperature floor" : a.detected_by.split(";")[0]}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      <Card className="col-span-5" title="Contract rules: does cheating pay?">
        <table className="w-full text-base" data-testid="rules-table">
          <tbody>
            {rules.rules.map((r: Any) => (
              <tr key={r.attack} className="border-b border-line/60 align-top">
                <td className="py-1.5 pr-2 text-2xl" style={{ color: r.holds ? COLORS.cool : COLORS.hot }}>{r.holds ? "✓" : "✗"}</td>
                <td className="py-1.5 pr-2 font-semibold">{r.title}</td>
                <td className="py-1.5 text-muted"><Num src={`rules.json ${r.attack}: ${r.evidence?.[0]?.basis ?? ""}`}>{r.why}</Num></td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="mt-2 text-base text-muted">
          Temperature lies are not caught by the witness; the bill uses at least the temperature the witnessed power implies (−2σ).
        </p>
        {thermal && (() => {
          const ten = thermal.by_attack.find((b: Any) => b.label === "underreport_heat -10C");
          return (
            <p className="mt-2 text-base text-muted" data-testid="thermal-line">
              Thermal-consistency check:{" "}
              <Num src={`artifacts/tamper/thermal.json by_attack[underreport_heat -10C]: ${ten.n_events} held-out events`}>catches a 10 °C lie in {frac(ten.det_window, 0)} of cases (median {num(ten.median_delay_min, 0)} min)</Num>, but{" "}
              <Num src={`artifacts/tamper/thermal.json verdict: ${thermal.verdict}`}>{num(thermal.far_per_1000_node_days, 0)} false alarms per 1,000 node-days</Num>: a corroborating flag, not an alarm.
            </p>
          );
        })()}
      </Card>
      <Card className="col-span-4" title="ROC: 20% under-report, caught within 1 h">
        <div className="h-64">
          <ResponsiveContainer>
            <ScatterChart margin={{ top: 5, right: 10, bottom: 24, left: 0 }}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="far" type="number" scale="log" domain={[1, 10000]} allowDataOverflow ticks={[1, 10, 100, 1000, 10000]}
                tickFormatter={(v) => v.toLocaleString("en-US")}
                label={{ value: "false alarms / 1,000 node-days", position: "insideBottom", offset: -14, fontSize: 16 }} />
              <YAxis dataKey="tpr" type="number" domain={[0, 100]} tickFormatter={(v) => `${v}%`} width={50} />
              <ZAxis range={[40, 40]} />
              <Tooltip formatter={(v: number, n: string) => [n === "tpr" ? `${num(v, 1)}%` : num(v, 1), n]} />
              <Scatter data={rocPts} fill={COLORS.cool} line />
              <ReferenceLine x={s.far_target_per_1000_node_days} stroke={COLORS.flat} strokeDasharray="5 4" />
            </ScatterChart>
          </ResponsiveContainer>
        </div>
      </Card>
      <Card className="col-span-4" title="Minutes from attack to alarm">
        <div className="h-64">
          <ResponsiveContainer>
            <BarChart data={delays} margin={{ top: 5, right: 10, bottom: 5, left: 0 }}>
              <XAxis dataKey="x" interval={2} tickFormatter={(v) => `${v}`} />
              <YAxis width={40} />
              <Tooltip labelFormatter={(l) => `${l}–${Number(l) + 10} min`} />
              <Legend verticalAlign="top" />
              <Bar dataKey="−40%" fill={COLORS.hot} />
              <Bar dataKey="−20%" fill={COLORS.cool} />
              <Bar dataKey="−10%" fill={COLORS.flat} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Card>
      <Card className="col-span-4" title="$ hidden before the alarm, per GPU">
        <div className="h-64">
          <ResponsiveContainer>
            <BarChart data={money} layout="vertical" margin={{ top: 5, right: 10, bottom: 5, left: 10 }}>
              <XAxis type="number" tickFormatter={(v) => `$${v.toFixed(2)}`} />
              <YAxis type="category" dataKey="name" width={112} tick={{ fontSize: 16 }} interval={0} />
              <Tooltip formatter={(v: number, n: string) => [usd(v, 3), n]} />
              <Legend verticalAlign="top" />
              <Bar dataKey="median" fill={COLORS.cool} />
              <Bar dataKey="p95" fill={COLORS.flat} />
            </BarChart>
          </ResponsiveContainer>
        </div>
        <p className="text-base text-muted">
          <Num src={`economics.json: ${econ.method}`}>At most {usd(Math.max(...money.map((m: Any) => m.p95)), 2)} per 6-hour attack (p95)</Num>, against a{" "}
          <Num src="rules.json penalty.penalty_month_usd: the month re-billed at p95">{usd(rules.penalty.penalty_month_usd, 0)}</Num> re-billed month.
        </p>
      </Card>
    </div>
  );
}

export default function Trust({ onInject, onReset }: ScreenProps) {
  const [tab, setTab] = useState<"live" | "fleet">("live");
  return (
    <div className="flex flex-col gap-4">
      <div className="flex gap-2">
        {[["live", "Live replay"], ["fleet", "Fleet results"]].map(([id, label]) => (
          <button key={id} data-testid={`tab-${id}`} onClick={() => setTab(id as "live" | "fleet")}
            className={`rounded-lg px-4 py-2 text-lg ${tab === id ? "bg-ink text-white" : "bg-white ring-1 ring-line"}`}>{label}</button>
        ))}
        <p className="ml-auto self-center text-lg font-medium">
          The only way to beat the witness is to actually run the GPU cooler, which is exactly what the reserve is meant to buy.
        </p>
      </div>
      {tab === "live" ? <Live onInject={onInject} onReset={onReset} /> : <Fleet />}
    </div>
  );
}
