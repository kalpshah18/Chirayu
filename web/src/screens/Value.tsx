import { Card, ErrorBox, Loading } from "../components/ui";
import { frac, num, useArtifact, usd, usdM } from "../lib";

export default function Value() {
  const { data: s, error } = useArtifact("structuring.json");
  if (error) return <ErrorBox />;
  if (!s) return <Loading what="portfolio results" />;

  const flat = s.lessor_view.flat_representative;
  const condition = s.lessor_view.condition_representative;
  const cover = s.representative_cover;
  const percent = (value: number) => `${num(value, 2)}%`;
  const rows = [
    ["Expected lessor loss", percent(flat.el_pct_pool), percent(condition.el_pct_pool), "Mean loss as a share of pool cost"],
    ["99th-percentile loss", percent(flat.var99_pct_pool), percent(condition.var99_pct_pool), "Share of pool cost"],
    ["Illustrative senior advance", frac(flat.advance, 2), frac(condition.advance, 2), "Same senior loss threshold in both scenarios"],
    ...(cover ? [["Modeled residual cover", usd(cover.flat_per_gpu), usd(cover.condition_per_gpu), "Per GPU, using each contract’s residual and reserve terms"]] : []),
  ];

  return (
    <Card title="Same synthetic portfolio, two lease designs" className="max-w-[1400px]">
      <p className="mb-5 text-lg text-muted">
        {s.setup.n_leases} leases · {usdM(s.setup.pool_cost, 0)} pool · {s.setup.term_months} months · {s.setup.n_paths.toLocaleString()} paths
      </p>
      <table className="w-full text-left text-lg" data-testid="matched-portfolio">
        <thead className="border-b border-line">
          <tr><th scope="col" className="pb-3">Modeled outcome</th><th scope="col" className="pb-3">Flat rent</th><th scope="col" className="pb-3">Condition-priced</th></tr>
        </thead>
        <tbody>
          {rows.map(([label, before, after, note]) => (
            <tr key={label} className="border-b border-line">
              <th scope="row" className="py-4 pr-4"><span>{label}</span><span className="block text-base font-normal text-muted">{note}</span></th>
              <td className="py-4 pr-4 text-2xl font-medium tabular-nums">{before}</td>
              <td className={`py-4 text-2xl font-semibold tabular-nums ${label === "Expected lessor loss" ? "text-cool" : ""}`}>{after}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-5 text-base text-muted">The mix is held fixed. Rent, reserves and modeled residual terms differ. The projection omits losses from missed reporting discrepancies.</p>
    </Card>
  );
}
