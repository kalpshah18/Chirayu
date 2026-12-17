import { expect, test, type Page, type TestInfo } from "@playwright/test";
import * as fs from "node:fs";
import * as path from "node:path";

// F3: one recording per demo moment plus an end-to-end run, and full-screen captures for backup slides.
const VIDEOS = path.resolve(process.cwd(), "../docs/finale/videos");
const FIG = path.resolve(process.cwd(), "../docs/finale/fig");
fs.mkdirSync(VIDEOS, { recursive: true });

async function keep(page: Page, name: string) {
  const v = page.video();
  await page.close();
  if (v) await v.saveAs(path.join(VIDEOS, `${name}.webm`));
}

async function open(page: Page, request: import("@playwright/test").APIRequestContext) {
  await request.post("/api/replay/reset");
  await page.goto("/");
  await expect(page.getByTestId("lease-review")).toBeVisible();
}

test.describe.configure({ mode: "serial" });

test("1 book", async ({ page, request }) => {
  await open(page, request);
  await page.keyboard.press("1");
  await expect(page.getByTestId("tail-bar")).toBeVisible();
  await page.waitForTimeout(2500);
  await page.screenshot({ path: path.join(FIG, "screen_book.png") });
  await page.mouse.wheel(0, 700);
  await page.waitForTimeout(3000);
  await page.mouse.wheel(0, -700);
  await page.waitForTimeout(2000);
  await keep(page, "1_book");
});

test("2 price", async ({ page, request }) => {
  await open(page, request);
  await page.keyboard.press("2");
  await expect(page.getByTestId("price-headline")).toBeVisible();
  await page.waitForTimeout(2500);
  await page.screenshot({ path: path.join(FIG, "screen_price.png") });
  await page.locator("select").nth(1).selectOption("steady_heavy");
  await page.waitForTimeout(1500);
  const slider = page.getByTestId("power-cap").locator("input");
  await slider.fill("2");
  await expect(page.getByTestId("cap-line")).toBeVisible();
  await page.waitForTimeout(3000);
  await page.screenshot({ path: path.join(FIG, "screen_price_cap80.png") });
  await slider.fill("4");
  await page.waitForTimeout(2000);
  await keep(page, "2_price");
});

test("3 value", async ({ page, request }) => {
  await open(page, request);
  await page.keyboard.press("3");
  await expect(page.getByTestId("matched-portfolio")).toBeVisible();
  await page.waitForTimeout(3000);
  await page.screenshot({ path: path.join(FIG, "screen_value.png") });
  await page.mouse.wheel(0, 600);
  await page.waitForTimeout(3000);
  await keep(page, "3_value");
});

test("4 trust", async ({ page, request }) => {
  await open(page, request);
  await page.keyboard.press("4");
  await expect(page.getByText("Monitoring recorded power · no review flag")).toBeVisible({ timeout: 15_000 });
  await page.waitForTimeout(6000);
  await page.screenshot({ path: path.join(FIG, "screen_trust.png") });
  await page.keyboard.press("i");
  await expect(page.getByTestId("alarm-banner")).toBeVisible({ timeout: 30_000 });
  await page.waitForTimeout(5000);
  await page.screenshot({ path: path.join(FIG, "screen_trust_alarm.png") });
  await page.keyboard.press("1");
  await expect(page.getByTestId("lease-review")).toContainText("$18,315 → $17,074");
  if (process.env.CHIRAYU_REVIEW_CAPTURE) {
    await page.screenshot({ path: process.env.CHIRAYU_REVIEW_CAPTURE });
  }
  await page.waitForTimeout(3000);
  await page.keyboard.press("4");
  await page.getByTestId("tab-fleet").click();
  await expect(page.getByTestId("fleet-results")).toBeVisible();
  await page.waitForTimeout(4000);
  await page.screenshot({ path: path.join(FIG, "screen_fleet.png") });
  await page.waitForTimeout(3000);
  await keep(page, "4_trust");
});

test("5 end to end", async ({ page, request }) => {
  await open(page, request);
  for (const k of ["1", "2", "3"]) {
    await page.keyboard.press(k);
    await page.waitForTimeout(6000);
  }
  await page.keyboard.press("4");
  await expect(page.getByText("Monitoring recorded power · no review flag")).toBeVisible({ timeout: 15_000 });
  await page.waitForTimeout(5000);
  await page.keyboard.press("i");
  await expect(page.getByTestId("alarm-banner")).toBeVisible({ timeout: 30_000 });
  await page.waitForTimeout(5000);
  await page.keyboard.press("1");
  await expect(page.getByTestId("lease-review")).toContainText("$18,315 → $17,074");
  await page.waitForTimeout(3000);
  await page.keyboard.press("4");
  await page.getByTestId("tab-fleet").click();
  await page.waitForTimeout(6000);
  await keep(page, "5_end_to_end");
});
