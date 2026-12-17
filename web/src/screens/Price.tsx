import { useMemo, useState } from "react";
import { Bar, BarChart, CartesianGrid, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card, ErrorBox, Loading, Num } from "../components/ui";
import { archColor, COLORS, num, useArtifact, usd, type Any } from "../lib";

function Side({ a, row, flat, term, arch }: { a: string; row: Any; flat: number; term: number; arch: Any }) {
  const color = archColor(a);
  const hist = arch.hist.counts.map((c: number, i: number) => ({
    x: ((arch.hist.edges[i] + arch.hist.edges[i + 1]) / 2).toFixed(2),
    n: c,
  }));
  const diff = row.diff_term;
  const src = `artifacts/pricer.json grid[archetype=${a}, term=${term}, m_bar=${row.m_bar}, cap=${row.cap}]`;
  return (
    <Card title={<span style={{ color }}>{arch.name}</span>} right={<span className="text-base text-muted">{arch.n_jobs} real jobs</span>}>
      <div className="text-base text-muted">{arch.description}</div>
      <div className="mt-3 grid grid-cols-2 gap-4">
        <div>
          <div className="text-base font-medium text-muted">GSU/h distribution (H100-equivalent)</div>
          <div className="h-48">
            <ResponsiveContainer>
              <BarChart data={hist} margin={{ top: 8, right: 8, bottom: 8, left: 0 }}>
                <XAxis dataKey="x" interval={3} />
                <YAxis allowDecimals={false} width={36} />
                <Tooltip formatter={(v: number) => [`${v} jobs`, "count"]} labelFormatter={(l) => `${l} GSU/h`} />
                <Bar dataKey="n" fill={color} />
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div className="text-base text-muted">
            mean <Num src={`artifacts/archetypes.json ${a}.gsu_h_mean (MIT Supercloud V100 traces, relative-stress bridge: assumption)`}>{num(row.gsu_h)} GSU/h</Num>
          </div>
        </div>
        <div>
          <div className="text-base font-medium text-muted">Monthly rent: base + reserve vs flat</div>
          <div className="h-48">
            <ResponsiveContainer>
              <BarChart data={[{ name: "rent", base: row.B, reserve: row.reserve_m }]} margin={{ top: 8, right: 40, bottom: 8, left: 8 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="name" hide />
                <YAxis width={60} domain={[0, Math.ceil(Math.max(flat, row.effective_m) * 1.15 / 100) * 100]} tickFormatter={(v) => `$${v}`} />
                <Tooltip formatter={(v: number, n: string) => [usd(v, 2), n]} />
                <Bar dataKey="base" stackId="r" fill={color} fillOpacity={0.55} name="base rent" barSize={110} />
                <Bar dataKey="reserve" stackId="r" fill={color} name="GSU reserve" barSize={110} />
                <ReferenceLine y={flat} stroke={COLORS.flat} strokeDasharray="8 5" strokeWidth={3}
                  label={{ value: `flat ${usd(flat)}`, position: "right", fill: COLORS.flat, fontSize: 16 }} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
      <table className="mt-3 w-full text-lg">
        <tbody>
          <tr><td className="text-muted">Base rent B</td><td className="text-right"><Num src={`${src}.B: solves K = B·a + PV(reserves) + PV(E[V_T])`}>{usd(row.B, 2)}</Num></td></tr>
          <tr><td className="text-muted">Reserve rate r</td><td className="text-right"><Num src={`${src}.r = −(1+y_m)^−T ∂E[V_T]/∂g at the archetype mean`}>{usd(row.r, 4)} / GSU</Num></td></tr>
          <tr><td className="text-muted">Expected reserve / month</td><td className="text-right"><Num src={`${src}.reserve_m = r × E[GSU per month]`}>{usd(row.reserve_m, 2)}</Num></td></tr>
          <tr className="font-semibold"><td>Effective monthly cost</td><td className="text-right"><Num src={`${src}.effective_m = B + r·E[GSU_m]`}>{usd(row.effective_m, 2)}</Num></td></tr>
          <tr className="font-semibold" style={{ color: diff >= 0 ? COLORS.cool : COLORS.hot }}>
            <td>{diff >= 0 ? "Saves vs flat" : "Pays more than flat"} over {term} months</td>
            <td className="text-right"><Num src={`${src}.diff_term = (flat − effective) × term, undiscounted as in the shortlist`}>{usd(Math.abs(diff))}</Num></td>
          </tr>
        </tbody>
      </table>
      {row.p_fail_T > 0.95 && (
        <p className="mt-2 text-base text-muted">
          At this archetype's mean wear the card is expected to fail within the term, so its value is recovered through the base rent, not the reserve.
        </p>
      )}
    </Card>
  );
}

function MatchedQuote() {
  const { data, error } = useArtifact("finale_validation.json");
  const { data: study, error: studyError } = useArtifact("finale_decisions.json");
  const [scenarioStress, setScenarioStress] = useState<number | null>(null);
  if (error || studyError) return <ErrorBox />;
  if (!data || !study) return <Loading what="the matched portfolio quote" />;
  const q = study.worked_quote;
  const stress = scenarioStress ?? q.example_ending_gsu;
  const retained = Math.min(q.deposit_total_usd, stress * q.tariff_usd_per_gsu);
  const refund = q.deposit_total_usd - retained;
  const paid = q.rent_monthly_usd * q.term_months + retained;
  const discount = (1 + q.monthly_discount_rate) ** -q.term_months;
  const pvPaid = q.flat_pv_usd / q.flat_monthly_usd * q.condition_monthly_cash_usd - refund * discount;
  return (
    <Card title="Worked lease from the matched portfolio">
      <p className="text-lg text-muted">{usd(q.asset_cost_usd)} GPU · {q.term_months} months · full term without default</p>
      <div className="mt-4 grid grid-cols-3 gap-4">
        <div className="rounded-lg bg-paper p-4">
          <div className="text-lg text-muted">Flat monthly cash outflow</div>
          <strong className="text-3xl">{usd(q.flat_monthly_usd, 2)}</strong>
        </div>
        <div className="rounded-lg bg-paper p-4">
          <div className="text-lg text-muted">Condition monthly cash outflow</div>
          <strong className="text-3xl" data-testid="condition-monthly-cash">{usd(q.condition_monthly_cash_usd, 2)}</strong>
          <p className="text-base text-muted">{usd(q.rent_monthly_usd, 2)} base + {usd(q.deposit_monthly_usd, 2)} deposit</p>
        </div>
        <div className="rounded-lg bg-paper p-4">
          <div className="text-lg text-muted">Extra monthly cash required</div>
          <strong className="text-3xl">+{num(q.monthly_upfront_premium_pct, 1)}%</strong>
          <p className="text-base text-muted">{usd(q.peak_escrow_usd, 2)} peak cash held before refund</p>
        </div>
      </div>
      <label className="mt-5 flex items-center gap-3 text-lg">
        Modeled stress at return (GSU)
        <input className="w-40 rounded-lg border border-line p-2" type="number" min="0" step="1000"
          value={stress} onChange={(e) => setScenarioStress(Math.max(0, Number(e.target.value)))}
          data-testid="quote-stress" />
      </label>
      <p className="mt-3 text-lg">At return the lessor keeps <strong>{usd(retained, 2)}</strong> at {usd(q.tariff_usd_per_gsu, 4)} per GSU, capped at deposits collected. The lessee receives <strong data-testid="quote-refund">{usd(refund, 2)}</strong> back.</p>
      <p className="mt-3 text-lg">Total paid after refund <strong>{usd(paid, 2)}</strong> · flat rent total <strong>{usd(q.flat_total_paid_usd, 2)}</strong></p>
      <p className="mt-2 text-lg">Discounted cost <strong>{usd(pvPaid, 2)}</strong> · flat rent <strong>{usd(q.flat_pv_usd, 2)}</strong> at {num(q.monthly_discount_rate * 100, 0)}% per month</p>
      <p className="mt-2 text-base text-muted">In the portfolio simulation, mean payments are {usd(q.expected_paid_nominal_usd.flat)} flat and {usd(q.expected_paid_nominal_usd.conditional_escrow)} with condition escrow.</p>
      <p className="mt-3 text-base text-muted" data-testid="price-headline">Both modeled quotes target {num(data.model_inputs.nominal_hurdle_pct, 0)}% nominal annual yield ({num(data.model_inputs.effective_hurdle_pct, 2)}% effective), gross of funding, tax and servicing costs.</p>
    </Card>
  );
}

export default function Price() {
  const { data: pricer, error } = useArtifact("pricer.json");
  const { data: arts } = useArtifact("archetypes.json");
  const [left, setLeft] = useState("light");
  const [right, setRight] = useState("steady_heavy");
  const [term, setTerm] = useState(36);
  const [mBar, setMBar] = useState(0.4);
  const [cap, setCap] = useState(1.0);

  const rows = useMemo(() => {
    if (!pricer) return null;
    const pick = (a: string) =>
      pricer.grid.find((g: Any) => g.archetype === a && g.term === term && Math.abs(g.m_bar - mBar) < 1e-9 && Math.abs(g.cap - cap) < 1e-9);
    return { l: pick(left), r: pick(right) };
  }, [pricer, left, right, term, mBar, cap]);

  if (error) return <ErrorBox />;
  if (!pricer || !arts || !rows?.l || !rows?.r) return <Loading what="lease quotes" />;
  const archById = Object.fromEntries(arts.archetypes.map((a: Any) => [a.id, a]));
  const flat = rows.l.flat;
  const [cool, hot] = rows.l.effective_m <= rows.r.effective_m ? [rows.l, rows.r] : [rows.r, rows.l];
  const y = pricer.defaults.annual_yield;
  const caps: number[] = pricer.grid_axes.cap;

  return (
    <div className="flex flex-col gap-5">
      <MatchedQuote />
      <details className="rounded-xl bg-white p-5 ring-1 ring-line">
        <summary className="cursor-pointer text-lg font-medium">Standalone workload calculator · separate from the matched portfolio</summary>
      <div className="p-2 text-[28px] font-semibold leading-snug">
        <span style={{ color: archColor(cool.archetype) }}>{archById[cool.archetype].name}</span> saves{" "}
        <Num src={`pricer.json grid diff_term (${cool.archetype}, ${term} months)`}>{usd(Math.max(cool.diff_term, 0))}</Num> over {term} months;{" "}
        <span style={{ color: archColor(hot.archetype) }}>{archById[hot.archetype].name}</span>{" "}
        {hot.diff_term < 0 ? (
          <>pays <Num src={`pricer.json grid −diff_term (${hot.archetype}, ${term} months)`}>{usd(-hot.diff_term)}</Num> more</>
        ) : (
          <>saves <Num src={`pricer.json grid diff_term (${hot.archetype}, ${term} months)`}>{usd(hot.diff_term)}</Num></>
        )}. Both modeled quotes target{" "}
        <Num src="Nominal annual lessor yield used to solve the modeled quotes">{(100 * y).toFixed(0)}%</Num> nominal annual yield.
      </div>
      <div className="flex flex-wrap items-center gap-6 text-lg">
        {[["Left", left, setLeft], ["Right", right, setRight]].map(([lab, val, set]) => (
          <label key={lab as string} className="flex items-center gap-2">
            {lab as string}
            <select value={val as string} onChange={(e) => (set as (s: string) => void)(e.target.value)}
              className="rounded-lg border border-line bg-white px-3 py-1.5 text-lg">
              {pricer.grid_axes.archetype.map((a: string) => <option key={a} value={a}>{archById[a].name}</option>)}
            </select>
          </label>
        ))}
        <label className="flex items-center gap-2">Term
          <select value={term} onChange={(e) => setTerm(Number(e.target.value))} className="rounded-lg border border-line bg-white px-3 py-1.5 text-lg">
            {pricer.grid_axes.term.map((t: number) => <option key={t} value={t}>{t} months</option>)}
          </select>
        </label>
        <label className="flex items-center gap-2">
          <Num src="configs/risk_params.yaml residual.market_residual_frac: base 0.40, band 0.10-0.80 (lenders 10-60%, Silicon Data ~80%)">Market residual m̄</Num>
          <select value={mBar} onChange={(e) => setMBar(Number(e.target.value))} className="rounded-lg border border-line bg-white px-3 py-1.5 text-lg">
            {pricer.grid_axes.m_bar.map((m: number) => <option key={m} value={m}>{m.toFixed(2)}</option>)}
          </select>
        </label>
        {caps.length > 1 && (
          <label className="flex items-center gap-3" data-testid="power-cap">
            Power cap
            <input type="range" min={0} max={caps.length - 1} step={1} value={caps.indexOf(cap)}
              onChange={(e) => setCap(caps[Number(e.target.value)])} className="w-48" />
            <span className="w-28 whitespace-nowrap">{(100 * cap).toFixed(0)}% TDP</span>
          </label>
        )}
        <span className="text-base text-muted">flat rent (pool prior, no reserve): <Num src="pricer.json grid flat">{usd(flat, 2)}</Num></span>
      </div>
      {cap < 1 && pricer.power_cap && (
        <div className="flex flex-col gap-1 rounded-xl bg-white px-5 py-3 text-lg ring-1 ring-line" data-testid="cap-line">
          {[left, right].map((a) => {
            const l0 = pricer.grid.find((g: Any) => g.archetype === a && g.term === term && Math.abs(g.m_bar - mBar) < 1e-9 && g.cap === 1);
            const lc = a === left ? rows.l : rows.r;
            const d = lc.reserve_m - l0.reserve_m;
            const lv = pricer.power_cap.levels[String(cap)];
            return (
              <div key={a}>
                <span className="font-semibold" style={{ color: archColor(a) }}>{archById[a].name}</span>: cap at {(100 * cap).toFixed(0)}% →{" "}
                <Num src={`pricer.json grid reserve_m (cap ${cap}) − reserve_m (uncapped); GSU/h ${num(l0.gsu_h)} → ${num(lc.gsu_h)} (artifacts/powercap.json: Summit-fitted R = ${num(pricer.power_cap.thermal_model.r_c_per_w, 3)} °C/W)`}>
                  {Math.abs(d) < 0.005 ? "reserve unchanged" : `reserve ${d < 0 ? "−" : "+"}${usd(Math.abs(d), 2)}/month`}
                </Num>, throughput{" "}
                <Num src={lv.throughput_source}>−{(100 * lv.throughput_penalty).toFixed(1)}%{lv.throughput_assumption ? " (assumption)" : ""}</Num>
              </div>
            );
          })}
        </div>
      )}
      <div className="grid grid-cols-2 gap-5">
        <Side a={left} row={rows.l} flat={flat} term={term} arch={archById[left]} />
        <Side a={right} row={rows.r} flat={flat} term={term} arch={archById[right]} />
      </div>
      </details>
    </div>
  );
}
