import { useEffect, useState } from "react";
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

  useEffect(() => {
    fetch("/api/replay/info").then((r) => r.json()).then(setInfo).catch(() => undefined);
    const es = new EventSource("/api/replay/stream?speed=60");
    es.addEventListener("tick", (e) => {
      const t = JSON.parse((e as MessageEvent).data);
      setTicks((xs) => t.tick <= (xs[xs.length - 1]?.tick ?? -1) ? [t] : [...xs.slice(-(WINDOW - 1)), t]);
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
            <Num src="ClusterWise / OLCF Summit, CC BY 4.0. This window was selected for the demonstration.">
              Recorded Summit node · {info.length_min} minutes at {frac(info.load_frac_mean, 0)} mean load · 60× replay
            </Num>
          ) : "connecting…"}
        </div>
        <div className="ml-auto flex gap-3">
          <button onClick={onInject} data-testid="inject" className="rounded-lg bg-hot px-4 py-2 text-lg text-white">Simulate 20% under-report <Key k="i" /></button>
          <button onClick={onReset} data-testid="reset" className="rounded-lg bg-white px-4 py-2 text-lg ring-1 ring-line">Reset <Key k="r" /></button>
        </div>
      </div>

      {t?.alarm_latched ? (
        <div data-testid="alarm-banner" className="col-span-12 rounded-xl bg-hot px-6 py-4 text-[32px] font-semibold text-white">
          Power discrepancy{t.alarm_delay_ticks ? ` after ${t.alarm_delay_ticks} replayed minutes` : ""} · {info?.lease_id ?? "L0142"} flagged for review
        </div>
      ) : (
        <div className="col-span-12 rounded-xl bg-white px-6 py-4 text-2xl text-muted ring-1 ring-line">
          {t?.attack ? "Simulation running · checking the node power reading" : "Monitoring recorded power · no review flag"}
        </div>
      )}

      <Card title="Reported GPU power and recorded node power" className="col-span-8">
        <div className="h-72">
          <ResponsiveContainer>
            <LineChart data={data} margin={{ top: 5, right: 20, bottom: 5, left: 10 }}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="tick" tickFormatter={(v) => `${v}m`} />
              <YAxis tickFormatter={(v) => `${v} W`} width={80} domain={["auto", "auto"]} />
              <Tooltip formatter={(v: number, n: string) => [`${num(v, 0)} W`, n]} />
              <Legend verticalAlign="top" />
              <Line dataKey="reported" name="reported GPU power" stroke={COLORS.cool} dot={false} strokeWidth={3} isAnimationActive={false} />
              <Line dataKey="witness" name="recorded node PSU power" stroke={COLORS.witness} dot={false} strokeWidth={3} isAnimationActive={false} />
              <Line dataKey="predicted" name="estimated node power" stroke={COLORS.cool} strokeDasharray="6 4" dot={false} strokeWidth={2} isAnimationActive={false} />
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
              <YAxis width={40} domain={[0, (max: number) => Math.max(max, (t?.h ?? 3) + 1)]} />
              <ReferenceLine y={t?.h ?? 3} stroke={COLORS.hot} strokeDasharray="6 4" strokeWidth={2} label={{ value: `h = ${t?.h ?? 3}`, position: "insideTopRight", fill: COLORS.hot, fontSize: 16 }} />
              <Line dataKey="cusum" stroke="#1a202c" dot={false} strokeWidth={3} isAnimationActive={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
        <div className="text-base text-muted">Standardized difference <Num src="Recorded node power minus estimated node power, divided by model noise">{t?.z == null ? "—" : num(t.z, 2)}</Num></div>
      </Card>

      <div className="col-span-12 grid grid-cols-2 gap-4">
        {[
          ["Stress from original trace", t?.gsu_true, "Modeled GPU Stress Units per GPU from the recorded trace"],
          ["Stress from simulated report", t?.gsu_reported, "Modeled GPU Stress Units per GPU from the simulated report"],
        ].map(([label, v, src]) => (
          <div key={label as string} className="rounded-xl bg-white p-4 ring-1 ring-line">
            <div className="text-base uppercase tracking-wide text-muted">{label as string}</div>
            <div className="text-[32px] font-semibold">
              <Num src={src as string}>{v == null ? "—" : `${num(v as number, 2)} GSU`}</Num>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function Fleet() {
  const { data: s, error } = useArtifact("tamper/summary.json");
  const { data: study, error: studyError } = useArtifact("finale_decisions.json");
  const { data: roc } = useArtifact("tamper/roc.json");
  const { data: econ } = useArtifact("tamper/economics.json");
  const { data: thermal } = useArtifact("tamper/thermal.json", true);
  if (error || studyError) return <ErrorBox />;
  if (!s || !roc || !econ || !study) return <Loading what="fleet results" />;
  const example = study.telemetry_review.mixes.held_out_mix.scenarios.find((r: Any) =>
    r.events_per_1000_node_days === 5 && r.review_cost_usd === 15 && r.exposed_usd_per_incident === 250
    && r.mitigation_fraction_of_remaining_exposure === .5);
  const underreport = s.by_attack.find((a: Any) => a.label === "underreport_load k=0.8");
  const high = underreport.by_load[">60%"];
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
            {num(s.far_per_1000_node_days, 1)} per 1,000 node-days · target {s.far_target_per_1000_node_days}
          </Num></span>}>
        <table className="w-full text-base" data-testid="fleet-results">
          <thead>
            <tr className="border-b border-line text-left"><th className="py-1.5">Simulated discrepancy</th><th className="text-right">≤ 10 min</th><th className="text-right">≤ 1 h</th><th className="text-right">≤ 6 h</th><th className="text-right">median delay</th></tr>
          </thead>
          <tbody>
            {s.by_attack.map((a: Any) => (
              <tr key={a.label} className="border-b border-line/60">
                <td className="py-1">{PLAIN[a.label] ?? a.label}</td>
                <td className="pl-3 text-right"><Num src={`summary.json by_attack[${a.label}].det_10m`}>{frac(a.det_10m, 0)}</Num></td>
                <td className="pl-3 text-right"><Num src={`summary.json by_attack[${a.label}].det_1h`}>{frac(a.det_1h, 0)}</Num></td>
                <td className="pl-3 text-right font-semibold"><Num src={`summary.json by_attack[${a.label}].det_window (${a.n_events} events)`}>{frac(a.det_window, 0)}</Num></td>
                <td className="pl-3 text-right">{a.det_window > 0.05 ? `${num(a.median_delay_min, 0)} min` : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      <Card className="col-span-5" title="20% lower reported GPU power">
        <p className="text-xl"><strong>{Math.round(underreport.det_1h * underreport.n_events)}/{underreport.n_events}</strong> flagged within one hour across all loads.</p>
        <p className="mt-3 text-xl"><strong>{Math.round(high.det_1h * high.n)}/{high.n}</strong> flagged within one hour above 60% load.</p>
        <p className="mt-4 text-base text-muted">The recorded supply measurement covers the whole Summit node. Simulated discrepancies support manual review. The held-out false alert rate exceeded the target.</p>
        <p className="mt-3 text-base text-muted" data-testid="review-cost-example">
          In a costing example with five incidents and {usd(example.review_cost_usd)} per review, analyst workload is {num(example.reviews_per_1000_node_days, 1)} reviews per 1,000 node-days. Break-even requires {usd(example.break_even_exposure_usd_per_incident)} of actionable exposure per incident at the assumed mitigation rate.
        </p>
        {thermal && (() => {
          const ten = thermal.by_attack.find((b: Any) => b.label === "underreport_heat -10C");
          return (
            <p className="mt-2 text-base text-muted" data-testid="thermal-line">
              Thermal-consistency check:{" "}
              <Num src={`artifacts/tamper/thermal.json by_attack[underreport_heat -10C]: ${ten.n_events} held-out events`}>catches a 10 °C lie in {frac(ten.det_window, 0)} of cases (median {num(ten.median_delay_min, 0)} min)</Num>, but{" "}
              <Num src="Held-out thermal-consistency results">{num(thermal.far_per_1000_node_days, 0)} false alarms per 1,000 node-days</Num>. For corroboration only.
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
          Modeled reserve differences in replayed scenarios. The percentiles describe the simulated sample.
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
          A second power reading helps flag sustained reporting discrepancies for review.
        </p>
      </div>
      {tab === "live" ? <Live onInject={onInject} onReset={onReset} /> : <Fleet />}
    </div>
  );
}
