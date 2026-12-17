import { useState } from "react";
import { Card, ErrorBox, Loading } from "../components/ui";
import { num, useArtifact, usd, usdM } from "../lib";

export default function Value() {
  const { data: s, error } = useArtifact("finale_validation.json");
  const { data: study, error: studyError } = useArtifact("finale_decisions.json");
  const [world, setWorld] = useState("reference");
  if (error || studyError) return <ErrorBox />;
  if (!s || !study) return <Loading what="underwriting and portfolio results" />;

  const { scenarios } = s.main_obligor_case;
  const flat = scenarios.flat;
  const condition = scenarios.conditional_escrow;
  const percent = (value: number) => `${num(value, 2)}%`;
  const rows = [
    ["Mean shortfall", percent(flat.mean_pct), percent(condition.mean_pct), "Mean positive gap versus purchase cost"],
    ["99th-percentile shortfall", percent(flat.p99_pct), percent(condition.p99_pct), "Share of pool purchase cost"],
    ["Worst 1% average", percent(flat.es99_pct), percent(condition.es99_pct), "Share of pool purchase cost"],
    ["Illustrative senior advance", percent(flat.advance_pct), percent(condition.advance_pct), "0.5% loss exceedance threshold"],
    ["Lessor return", percent(flat.irr_expected_receipts_pct), percent(condition.irr_expected_receipts_pct), "Effective annual IRR on mean cash flows"],
    ["Lessee payments", usd(flat.paid_usd_per_gpu), usd(condition.paid_usd_per_gpu), "Mean net nominal payments per GPU"],
  ];
  const selected = study.holdout[world];
  const comparison = selected.inspection.incremental.gsu_minus_operating_hours;
  const tested = study.holdout.reference.escrow.scenarios;

  return (
    <div className="flex max-w-[1500px] flex-col gap-5">
      <Card title="Condition evidence for underwriting" right={
        <label className="text-lg">Scenario{" "}
          <select className="rounded-lg border border-line bg-white p-2" value={world}
            onChange={(e) => setWorld(e.target.value)} data-testid="underwriting-scenario">
            <option value="reference">Reference assumptions</option>
            <option value="weak_wear">Weaker condition effects</option>
            <option value="zero_wear">Zero condition effects</option>
            <option value="alternative_wear">Alternative wear model</option>
            <option value="imperfect_reporting">Imperfect reporting</option>
          </select>
        </label>
      }>
        <p className="mb-4 text-lg text-muted">Held-out simulations · residual forecast at month 12 · optional inspection before resale</p>
        <table className="w-full text-left text-lg" data-testid="underwriting-results">
          <thead><tr className="border-b border-line">
            <th className="pb-3">Information available to the lessor</th>
            <th className="pb-3">Mean absolute forecast error</th>
            <th className="pb-3">Net inspection value / GPU</th>
          </tr></thead>
          <tbody>
            {[["market_age", "Market and age"], ["operating_hours", "Market, age and operating hours"],
              ["gsu", "Market, age, hours and GPU Stress Units"]].map(([key, label]) => (
                <tr className="border-b border-line" key={key}>
                  <th scope="row" className="py-4">{label}</th>
                  <td>{usd(selected.forecast.models[key].mae_usd)}</td>
                  <td>{usd(selected.inspection.models[key].net_pv_usd_per_gpu, 2)}</td>
                </tr>
            ))}
          </tbody>
        </table>
        <p className="mt-4 text-lg"><strong>{usd(comparison.net_pv_usd_per_gpu, 2)} per GPU</strong> modeled incremental inspection value versus operating hours, with {usd(study.configuration.inspection.cost_usd_at_inspection)} per inspection.</p>
        <p className="mt-2 text-base text-muted">Forecast outcomes and inspection economics depend on the scenario assumptions. Live resale and inspection data are needed to validate the results.</p>
      </Card>
      <details className="rounded-xl bg-white p-5 ring-1 ring-line">
        <summary className="cursor-pointer text-lg font-medium" data-testid="show-contracts">Compare the same portfolio under different contracts</summary>
        <p className="mt-4 text-base text-muted">Optimized escrow on held-out paths · worst 1% average shortfall {percent(tested.fixed.es99_pct)} fixed vs {percent(tested.condition.es99_pct)} condition. Mean discounted lessee payments {usd(tested.fixed.mean_lessee_pv_usd)} vs {usd(tested.condition.mean_lessee_pv_usd)}.</p>
    <Card title="Same synthetic portfolio, two lease designs" className="max-w-[1500px]">
      <p className="mb-5 text-lg text-muted">
        {s.portfolio.leases} leases · {usdM(s.portfolio.purchase_cost_usd, 0)} pool · {s.configuration.term_months} months · {s.portfolio.obligors.length} borrowers · {s.configuration.evaluation_paths.toLocaleString()} paths
      </p>
      <table className="w-full text-left text-lg" data-testid="matched-portfolio">
        <thead className="border-b border-line">
          <tr><th scope="col" className="pb-3">Modeled outcome</th><th scope="col" className="pb-3">Flat rent</th><th scope="col" className="pb-3">Condition escrow</th></tr>
        </thead>
        <tbody>
          {rows.map(([label, before, after, note]) => (
            <tr key={label} className="border-b border-line">
              <th scope="row" className="py-3 pr-4"><span>{label}</span><span className="block text-base font-normal text-muted">{note}</span></th>
              <td className="py-3 pr-4 text-2xl font-medium tabular-nums">{before}</td>
              <td className="py-3 text-2xl font-medium tabular-nums">{after}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <details className="mt-4 text-base text-muted">
        <summary className="cursor-pointer font-medium">Forecast-only and fixed-escrow controls</summary>
        <p className="mt-2">With the same contract, the forecast-only control has identical cash flows. The pooled escrow control assesses a fixed usage charge and averages {percent(scenarios.pooled_escrow.mean_pct)} shortfall.</p>
        <p className="mt-1">The model omits losses from missed reporting discrepancies and the cost of manual review.</p>
      </details>
    </Card>
      </details>
    </div>
  );
}
