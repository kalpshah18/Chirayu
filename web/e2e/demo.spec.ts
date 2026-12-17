import { expect, test } from "@playwright/test";

// PLAN §5 E: visit all four screens, press `i` on the Trust screen and assert the alarm banner appears.
test("demo runs: four screens, spoof raises the alarm, Book flags the lease", async ({ page, request }) => {
  const offsite: string[] = [];
  await page.route("**/*", (route) => {
    const url = route.request().url();
    if (new URL(url).hostname === "127.0.0.1") return route.continue();
    offsite.push(url);
    return route.abort();
  });
  const response = await request.get("/api/artifacts/finale_validation.json");
  expect(response.ok()).toBe(true);
  const validation = await response.json();
  const research = await request.get("/api/artifacts/finale_decisions.json");
  expect(research.ok()).toBe(true);
  const study = await research.json();
  const formatUsd = (x: number) => x.toLocaleString("en-US", { style: "currency", currency: "USD" });
  await request.post("/api/replay/reset");
  await page.goto("/");

  await page.keyboard.press("1");
  await expect(page.getByTestId("screen-book")).toBeVisible();
  await expect(page.getByText("Matched synthetic portfolio · condition escrow · 36 months")).toBeVisible();
  await expect(page.getByTestId("lease-L0142")).toBeVisible();

  await page.keyboard.press("2");
  await expect(page.getByTestId("screen-price")).toBeVisible();
  await expect(page.getByTestId("price-headline")).toContainText("12% nominal annual yield");
  const quote = validation.main_obligor_case.worked_lease;
  await expect(page.getByTestId("condition-monthly-cash")).toHaveText(formatUsd(study.worked_quote.condition_monthly_cash_usd));
  await expect(page.getByTestId("quote-refund")).toHaveText(formatUsd(quote.refund_usd));
  await page.getByTestId("quote-stress").fill("0");
  await expect(page.getByTestId("quote-refund")).toHaveText(formatUsd(quote.deposit_total_usd));

  await page.getByTestId("nav-value").click();
  await expect(page.getByTestId("screen-value")).toBeVisible();
  const comparison = page.getByTestId("underwriting-results").getByRole("row", { name: /GPU Stress Units/ });
  const wholeUsd = (x: number) => Math.round(x).toLocaleString("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });
  await expect(comparison).toContainText(wholeUsd(study.holdout.reference.forecast.models.gsu.mae_usd));
  await page.getByTestId("underwriting-scenario").selectOption("zero_wear");
  await expect(comparison).toContainText(wholeUsd(study.holdout.zero_wear.forecast.models.gsu.mae_usd));
  await page.getByTestId("show-contracts").click();
  const metrics = validation.main_obligor_case.scenarios;
  for (const [label, key] of [["Mean shortfall", "mean_pct"], ["99th-percentile shortfall", "p99_pct"],
    ["Worst 1% average", "es99_pct"], ["Illustrative senior advance", "advance_pct"]]) {
    const cells = page.getByTestId("matched-portfolio").getByRole("row", { name: new RegExp(label) }).getByRole("cell");
    await expect(cells).toHaveText([metrics.flat, metrics.conditional_escrow].map((m) => m[key].toFixed(2) + "%"));
  }

  await page.getByTestId("nav-trust").click();
  await expect(page.getByTestId("screen-trust")).toBeVisible();
  await expect(page.getByText("Monitoring recorded power · no review flag")).toBeVisible({ timeout: 15_000 });
  await page.waitForTimeout(2_000);
  await page.keyboard.press("i");
  await expect(page.getByTestId("alarm-banner")).toContainText("L0142 flagged for review", { timeout: 30_000 });

  await page.keyboard.press("1");
  await expect(page.getByTestId("lease-review")).toContainText("$18,315 → $17,074", { timeout: 10_000 });
  const markHeading = page.getByRole("columnheader", { name: "Mark", exact: true });
  await expect(markHeading).toBeVisible();
  expect(await markHeading.evaluate((heading) => {
    const table = heading.closest("table")!;
    const scroller = table.parentElement!;
    const mark = table.querySelector<HTMLTableRowElement>('[data-testid="lease-L0141"]')!
      .cells[heading.cellIndex].querySelector(".tip")!;
    scroller.scrollTop += mark.getBoundingClientRect().top - heading.getBoundingClientRect().top - 4;
    const bounds = mark.getBoundingClientRect();
    const topElement = document.elementFromPoint(bounds.left + bounds.width / 2, bounds.top + 4);
    return topElement?.closest("th") === heading;
  })).toBe(true);

  await page.keyboard.press("4");
  await page.getByTestId("tab-fleet").click();
  await expect(page.getByTestId("fleet-results")).toBeVisible();
  await expect(page.getByText(/24.5 per 1,000 node-days · target 10/)).toBeVisible();
  await expect(page.getByTestId("review-cost-example")).toContainText("Break-even");

  await page.keyboard.press("r");
  await page.getByTestId("tab-live").click();
  await expect(page.getByTestId("alarm-banner")).toHaveCount(0, { timeout: 10_000 });
  expect(offsite).toEqual([]);
});
