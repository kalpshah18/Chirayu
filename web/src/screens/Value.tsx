import { Area, AreaChart, Bar, BarChart, CartesianGrid, Legend, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card, ErrorBox, Loading, Num, Tile } from "../components/ui";
import { COLORS, frac, num, pct, useArtifact, usd, type Any } from "../lib";

export default function Value() {
  const { data: s, error } = useArtifact("structuring.json");
  if (error) return <ErrorBox error={error} />;
  if (!s) return <Loading what="structuring.json" />;
  const h = s.histograms;
  const dist = h.world0_prob.map((p0: number, i: number) => ({
    x: Number(((h.edges[i] + h.edges[i + 1]) / 2).toFixed(1)),
    w0: p0,
    w1: h.world1_prob[i],
  }));
  const lv = s.lender_view;
  const t0 = lv.tranches.world0, t1 = lv.tranches.world1;
  const stacks = [
    { name: "No condition data", equity: 100 * t0.equity, mezzanine: 100 * t0.mezzanine, senior: 100 * t0.senior },
    { name: "With Chirayu", equity: 100 * t1.equity, mezzanine: 100 * t1.mezzanine, senior: 100 * t1.senior },
  ];
  const sav = s.saving, fee = s.fee;
  const pis: number[] = [...new Set<number>(s.sensitivity.map((g: Any) => g.pi))];
  const ws: number[] = [...new Set<number>(s.sensitivity.map((g: Any) => g.w))];
  const subs: number[] = [...new Set<number>(s.sensitivity.map((g: Any) => g.s_sub_bp))];
  const cell = (pi: number, w: number, sub: number) => s.sensitivity.find((g: Any) => g.pi === pi && g.w === w && g.s_sub_bp === sub);

  return (
    <div className="grid grid-cols-12 gap-5">
      <div className="col-span-12 grid grid-cols-5 gap-4">
        <Tile label="Lessor EL, no data" value={pct(s.world0.el_pct_pool)} tone={COLORS.flat}
          sub={`flat rent, lender assumes a ${frac(s.setup.w_adverse, 0)} chance of the hot-heavy book`}
          src="artifacts/structuring.json world0.el_pct_pool: mixture of the representative and adverse (5/25/70) books, flat rent, no reserve" />
        <Tile label="Lessor EL, with Chirayu" value={pct(s.world1.el_pct_pool)} tone={COLORS.cool}
          sub="rent and reserve follow condition"
          src={`artifacts/structuring.json world1.el_pct_pool (${s.setup.world1_ce_basis} book, the conservative choice)`} />
        <Tile label="Residual insurance / GPU" value={`${usd(s.insurance.per_gpu_without_data)} → ${usd(s.insurance.per_gpu_with_data)}`}
          sub={`−${s.insurance.reduction_pct.toFixed(0)}% premium`}
          src={`artifacts/structuring.json insurance: ${s.insurance.method}; θ = ${s.insurance.theta}`} />
        <Tile label="Lender saving" value={`${num(sav.bp_per_year, 1)} bp/yr`} tone={COLORS.cool}
          sub={<span>{usd(sav.usd_per_gpu_year)}/GPU/yr · {usd(sav.programme_usd_per_year)}/yr per $1bn</span>}
          src={`artifacts/structuring.json saving.bp_per_year = ΔAdv × (s_sub − s_senior) = ${num(lv.d_adv_pp, 2)} pp × (${s.spreads.sub_bp} − ${s.spreads.senior_bp}) bp`} />
        <Tile label="Chirayu fee" value={`${num(fee.bp_per_year, 0)} bp/yr`} tone={COLORS.flat}
          sub={`${usd(fee.usd_per_gpu_month)}/GPU-month`}
          src="configs/risk_params.yaml value_of_data.fee_usd_per_gpu_month (assumption): $4 × 12 / $30,000" />
      </div>

      <Card title="Pool loss at lease end" className="col-span-7"
        right={<span className="text-base text-muted">500 leases × $30k, 36 months, {s.setup.n_paths.toLocaleString()} paths</span>}>
        <div className="h-80">
          <ResponsiveContainer>
            <AreaChart data={dist} margin={{ top: 10, right: 20, bottom: 24, left: 10 }}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="x" type="number" domain={[0, "dataMax"]} tickFormatter={(v) => `${v}%`}
                label={{ value: "loss, % of pool cost", position: "insideBottom", offset: -14, fontSize: 16 }} />
              <YAxis hide />
              <Tooltip formatter={(v: number, n: string) => [`${(100 * v).toFixed(2)}% of paths`, n]} labelFormatter={(l) => `${l}% of pool`} />
              <Legend verticalAlign="top" />
              <Area type="monotone" dataKey="w0" name="No condition data" stroke={COLORS.flat} fill={COLORS.flat} fillOpacity={0.3} />
              <Area type="monotone" dataKey="w1" name="With Chirayu" stroke={COLORS.cool} fill={COLORS.cool} fillOpacity={0.3} />
              <ReferenceLine x={s.world0.var99_pct_pool} stroke={COLORS.flat} strokeDasharray="6 4" strokeWidth={2} />
              <ReferenceLine x={s.world1.var99_pct_pool} stroke={COLORS.cool} strokeDasharray="6 4" strokeWidth={2} />
            </AreaChart>
          </ResponsiveContainer>
        </div>
        <p className="text-base text-muted">
          Dashed: VaR99,{" "}
          <Num src="structuring.json world0.var99_pct_pool" className="text-flat">no data {pct(s.world0.var99_pct_pool)}</Num> vs{" "}
          <Num src="structuring.json world1.var99_pct_pool" className="text-cool">with Chirayu {pct(s.world1.var99_pct_pool)}</Num> of pool cost.
          The tail is mostly the market: condition data moves expected loss far more than the 99th percentile.
        </p>
      </Card>

      <Card title="Tranches" className="col-span-5"
        right={<span className="text-lg font-semibold text-cool"><Num src="artifacts/structuring.json lender_view.d_adv_pp = CE_0 − CE_1">ΔAdv +{num(lv.d_adv_pp, 2)} pp</Num></span>}>
        <div className="h-80">
          <ResponsiveContainer>
            <BarChart data={stacks} margin={{ top: 10, right: 10, bottom: 10, left: 0 }}>
              <XAxis dataKey="name" />
              <YAxis domain={[0, 100]} tickFormatter={(v) => `${v}%`} width={56} />
              <Tooltip formatter={(v: number, n: string) => [`${v.toFixed(2)}%`, n]} />
              <Legend verticalAlign="top" />
              <Bar dataKey="equity" stackId="t" fill={COLORS.hot} name="equity (= EL)" />
              <Bar dataKey="mezzanine" stackId="t" fill={COLORS.mid} name="mezzanine" />
              <Bar dataKey="senior" stackId="t" fill={COLORS.cool} name="senior" />
            </BarChart>
          </ResponsiveContainer>
        </div>
        <p className="text-base text-muted">
          Senior advance{" "}
          <Num src="structuring.json lender_view.advance0 = 1 − CE_0, CE = Q(1−π)(L)/(N·K), π = 0.5% (illustrative)">{frac(lv.advance0, 2)}</Num> →{" "}
          <Num src="structuring.json lender_view.advance1">{frac(lv.advance1, 2)}</Num>. {s.lender_view.tranche_note}.
        </p>
      </Card>

      <Card title="Sensitivity: saving in bp/yr" className="col-span-7">
        <table className="w-full text-lg">
          <thead>
            <tr className="border-b border-line text-left">
              <th className="py-1.5">Senior target π</th><th>Weight on hot-heavy book w</th>
              {subs.map((x) => <th key={x} className="text-right">s_sub {x} bp</th>)}
            </tr>
          </thead>
          <tbody>
            {pis.flatMap((pi) => ws.map((w) => (
              <tr key={`${pi}-${w}`} className={`border-b border-line/60 ${pi === s.setup.pi && w === s.setup.w_adverse ? "bg-blue-50 font-semibold" : ""}`}>
                <td className="py-1">{(100 * pi).toFixed(2)}%</td><td>{w}</td>
                {subs.map((x) => {
                  const g = cell(pi, w, x);
                  return <td key={x} className="text-right"><Num src={`structuring.json sensitivity[π=${pi}, w=${w}, s_sub=${x}]: ΔAdv ${g ? num(g.d_adv_pp, 2) : "?"} pp`}>{g ? num(g.saving_bp, 1) : "—"}</Num></td>;
                })}
              </tr>
            )))}
          </tbody>
        </table>
      </Card>

      <Card title="Spreads and sources" className="col-span-5">
        <ul className="space-y-3 text-lg">
          <li><span className="font-semibold">Senior SOFR + {s.spreads.senior_bp} bp</span>: <span className="text-base text-muted">{s.spreads.senior_source}</span></li>
          <li><span className="font-semibold">Subordinated SOFR + {s.spreads.sub_bp} bp</span> (band {s.spreads.sub_grid_bp.join(" / ")}): <span className="text-base text-muted">{s.spreads.sub_source}</span></li>
          <li className="text-base text-muted">Senior target exceedance probabilities are illustrative. The saving is shown as computed, never tuned.</li>
        </ul>
      </Card>
    </div>
  );
}
