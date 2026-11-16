/**
 * Browser/UI qualification of shared controls through the real Data route.
 * HTTP responses are explicit synthetic fixtures. This proves layout, paging and native
 * modal keyboard behavior; it does not qualify API/storage, data fitness or authoring agents.
 */
import { mkdir } from "node:fs/promises";
import path from "node:path";
import { expect, test } from "@playwright/test";

test.beforeEach(async ({ page }) => {
  test.skip(process.env.CONSOLE_UI_TESTS !== "1", "Opt in to the isolated UI fixture campaign.");
  const datasets = Array.from({ length: 25 }, (_, index) => ({
    asset_class: "stock", symbol: `S${String(index).padStart(2, "0")}`, timeframe: "1Min", source: "fixture",
    first_ts: "2026-09-10T13:30:00Z", last_ts: "2026-09-10T20:00:00Z", bar_count: 390,
  }));
  await page.route("**/health/workflows", route => route.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify(["data_qualification", "data_qualification_jobs", "saved_scopes"].map(key => ({ key, label: key, status: "available", detail: "Synthetic UI fixture." }))),
  }));
  await page.route("**/api/**", async (route) => {
    const url = new URL(route.request().url());
    const empty = { items: [], page: { limit: 20, offset: 0, total: 0, has_more: false }, total: 0, limit: 20, offset: 0 };
    let body: unknown = empty;
    if (url.pathname === "/api/market-data/datasets") body = { items: datasets, page: { limit: 500, offset: 0, total: 25, has_more: false } };
    else if (url.pathname === "/api/market-data/bars") body = { items: [{ symbol: url.searchParams.get("symbol"), timeframe: "1Min", ts: "2026-09-10T13:30:00Z", open: 100, high: 102, low: 99, close: 101, volume: 500, source: "fixture" }], page: { limit: 50000, offset: 0, total: 1, has_more: false } };
    else if (url.pathname === "/api/market-data/evidence") body = { state: "missing", evidence_reason: "Synthetic UI input has no qualification evidence.", coverage: {}, findings: [], warnings: [], provenance: [], manifest: null, quality: null };
    else if (url.pathname === "/api/authentication") body = { authenticated: false, principal_id: null, scope_id: null };
    else if (!["/api/data-scopes", "/api/market-data/snapshots", "/api/market-data/qualifications"].includes(url.pathname)) throw new Error(`Unexpected UI fixture request: ${url.pathname}`);
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
  });
});

test("bounded collection, retained selection and native dialog remain keyboard usable", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/data");
  const collection = page.getByRole("region", { name: "Available market data", exact: true });
  const scroll = page.getByRole("region", { name: "Available market data rows" });
  await expect(collection.getByRole("checkbox")).toHaveCount(12);
  await expect(collection.getByRole("button", { name: "Previous symbols" })).toBeDisabled();
  await page.getByLabel("Select S00 (stock)").check();
  await collection.getByRole("button", { name: "Next symbols" }).click();
  await page.getByLabel("Select S12 (stock)").check();
  await expect(page.getByRole("button", { name: "Remove S00" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Remove S12" })).toBeVisible();
  await collection.getByRole("searchbox", { name: "Search symbols" }).fill("S24");
  await expect(collection.getByRole("checkbox")).toHaveCount(1);
  await expect(collection.getByRole("button", { name: "Next symbols" })).toBeDisabled();
  await collection.getByRole("searchbox").clear();
  await scroll.focus();
  await expect(scroll).toBeFocused();
  expect(await scroll.evaluate(element => getComputedStyle(element).outlineStyle)).not.toBe("none");
  expect(await scroll.evaluate(element => element.scrollHeight > element.clientHeight)).toBe(true);
  expect(await page.locator("thead th").first().evaluate(element => getComputedStyle(element).position)).toBe("sticky");
  expect(await page.locator("body").evaluate(element => getComputedStyle(element).backgroundColor)).toBe("rgb(38, 38, 38)");
  const controlContrast = await collection.getByRole("searchbox").evaluate(element => {
    const style = getComputedStyle(element);
    const luminance = (colour: string) => {
      const channels = colour.match(/\d+/g)!.slice(0, 3).map(value => Number(value) / 255).map(value => value <= .04045 ? value / 12.92 : ((value + .055) / 1.055) ** 2.4);
      return channels[0]! * .2126 + channels[1]! * .7152 + channels[2]! * .0722;
    };
    return (luminance(style.borderTopColor) + .05) / (luminance(style.backgroundColor) + .05);
  });
  expect(controlContrast).toBeGreaterThanOrEqual(3);

  const artifactDir = process.env.CONSOLE_UI_ARTIFACTS ?? "test-results/workbench";
  await mkdir(artifactDir, { recursive: true });
  await collection.screenshot({ path: path.join(artifactDir, "collection-desktop.png") });
  const opener = page.getByRole("button", { name: "Check and save dataset", exact: true });
  await opener.click();
  const dialog = page.getByRole("dialog", { name: "Check and save dataset" });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByRole("button", { name: "Close Check and save dataset" })).toBeFocused();
  // Native modal dialogs make the background inert; browser-chrome tab stops are allowed.
  await opener.evaluate(element => element.focus());
  await expect(opener).not.toBeFocused();
  await page.keyboard.press("Tab");
  expect(await dialog.evaluate(element => element.contains(document.activeElement))).toBe(true);
  await dialog.screenshot({ path: path.join(artifactDir, "dialog-desktop.png") });
  await page.keyboard.press("Escape");
  await expect(dialog).not.toBeVisible();
  await expect(opener).toBeFocused();
  await page.setViewportSize({ width: 390, height: 844 });
  await collection.scrollIntoViewIfNeeded();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await collection.screenshot({ path: path.join(artifactDir, "collection-mobile.png") });
  expect(errors).toEqual([]);
});
