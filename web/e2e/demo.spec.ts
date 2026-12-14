import { expect, test } from "@playwright/test";

// PLAN §5 E: visit all four screens, press `i` on the Trust screen and assert the alarm banner appears.
test("demo runs: four screens, spoof raises the alarm, Book flags the lease", async ({ page, request }) => {
  await request.post("/api/replay/reset");
  await page.goto("/");
  await expect(page.getByTestId("footer")).toContainText("run_id");

  await page.keyboard.press("1");
  await expect(page.getByTestId("screen-book")).toBeVisible();
  await expect(page.getByTestId("tail-bar")).toBeVisible();
  await expect(page.getByTestId("lease-L0142")).toBeVisible();

  await page.keyboard.press("2");
  await expect(page.getByTestId("screen-price")).toBeVisible();
  await expect(page.getByTestId("price-headline")).toContainText("lessor still earns 12%");

  await page.keyboard.press("3");
  await expect(page.getByTestId("screen-value")).toBeVisible();
  await expect(page.getByText("Lender saving")).toBeVisible();

  await page.keyboard.press("4");
  await expect(page.getByTestId("screen-trust")).toBeVisible();
  await expect(page.getByText("Honest: reported power matches the witness")).toBeVisible({ timeout: 15_000 });
  await page.waitForTimeout(2_000);
  await page.keyboard.press("i");
  await expect(page.getByTestId("alarm-banner")).toBeVisible({ timeout: 30_000 });

  await page.keyboard.press("1");
  await expect(page.getByTestId("lease-L0142")).toContainText("worst case", { timeout: 10_000 });

  await page.keyboard.press("4");
  await page.getByTestId("tab-fleet").click();
  await expect(page.getByTestId("rules-table")).toBeVisible();

  await page.keyboard.press("r");
  await page.getByTestId("tab-live").click();
  await expect(page.getByTestId("alarm-banner")).toHaveCount(0, { timeout: 10_000 });
});
