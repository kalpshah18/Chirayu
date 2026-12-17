import { Card, ErrorBox, Loading } from "../components/ui";
import { num, useArtifact, usd, usdM } from "../lib";

export default function Value() {
  const { data: s, error } = useArtifact("finale_validation.json");
  if (error) return <ErrorBox />;
  if (!s) return <Loading what="portfolio results" />;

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

  return (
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
  );
}
