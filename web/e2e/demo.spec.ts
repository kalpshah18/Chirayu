import { expect, test } from "@playwright/test";

// PLAN §5 E: visit all four screens, press `i` on the Trust screen and assert the alarm banner appears.
test("demo runs: four screens, spoof raises the alarm, Book flags the lease", async ({ page, request }) => {
  await request.post("/api/replay/reset");
  await page.goto("/");

  await page.keyboard.press("1");
  await expect(page.getByTestId("screen-book")).toBeVisible();
  await expect(page.getByTestId("tail-bar")).toBeVisible();
  await expect(page.getByTestId("lease-L0142")).toBeVisible();

  await page.keyboard.press("2");
  await expect(page.getByTestId("screen-price")).toBeVisible();
  await expect(page.getByTestId("price-headline")).toContainText("Both modeled quotes target 12% yield");

  await page.keyboard.press("3");
  await expect(page.getByTestId("screen-value")).toBeVisible();
  await expect(page.getByTestId("matched-portfolio").getByText("7.71%", { exact: true })).toBeVisible();
  await expect(page.getByTestId("matched-portfolio").getByText("25.49%", { exact: true })).toBeVisible();

  await page.keyboard.press("4");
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

  await page.keyboard.press("r");
  await page.getByTestId("tab-live").click();
  await expect(page.getByTestId("alarm-banner")).toHaveCount(0, { timeout: 10_000 });
});
