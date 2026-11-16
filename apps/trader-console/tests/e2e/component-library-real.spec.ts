/**
 * Real Library browsing over human-authenticated HTTP and guarded PostgreSQL.
 * Synthetic meanings are created through the normal API; no responses are mocked.
 * This qualifies collection/reopening behavior, not model judgment or profitability.
 */
import { readFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { randomUUID } from "node:crypto";
import { test, expect } from "@playwright/test";

const runtime = process.env.CONSOLE_RESEARCH_RUNTIME;
const credentials = runtime ? JSON.parse(readFileSync(join(runtime, "browser-auth.private.json"), "utf8")) as { username: string; password: string } : undefined;
test.use({ trace: "off", httpCredentials: credentials });

function meaning(name: string, lookback = 2) {
  return { name, purpose: "Synthetic Library browser paging qualification", kind: "signal", operation: "ranked_session_return",
    parameters: { lookback_sessions: lookback, negate: false },
    input_contract: { kind: "session_total_return_index", universe: ["XLE", "XLP", "XLU"], horizon_sessions: 21, clock: "completed_session_close", history_sessions: 3 },
    output_contract: { kind: "signed_score_snapshot", units: "dimensionless" },
    field_origins: Object.fromEntries(["operation", "parameters", "input_contract", "output_contract", "numeric_policy", "missing_policy", "children"].map(key => [key, { origin: "operator_specified", reference: "Synthetic browser qualification brief" }])) };
}

test("large real collection retains snapshot pages, filters, history and exact reopening", async ({ page }) => {
  test.skip(!runtime, "Requires the isolated authenticated research API fixture");
  test.setTimeout(120_000);
  page.setDefaultTimeout(10_000);
  await page.goto("/api/authentication?sign_in=true");
  const prefix = `Library ${randomUUID().slice(0, 8)}`;
  const created = [];
  for (let index = 0; index < 45; index++) {
    const response = await page.request.post("/api/research/components", { data: { definition: meaning(`${prefix} ${String(index).padStart(2, "0")}`, index === 0 ? 0 : 2) } });
    expect(response.status()).toBe(201);
    created.push(await response.json());
  }
  const failed = await page.request.post(`/api/research/components/${created[0].working_id}/formal-checks`, { data: { definition_ref: created[0].definition_ref } });
  expect(failed.status()).toBe(200);
  expect((await failed.json()).report.valid).toBe(false);
  const revised = await page.request.post(`/api/research/components/${created[1].working_id}/revisions`, { data: {
    operation_key: randomUUID(), expected_revision: created[1].revision, base_ref: created[1].definition_ref,
    rationale: "Retain a historical predecessor for browser reopening", definition: meaning(`${prefix} 01 revised`, 1),
  } });
  expect(revised.status()).toBe(200);
  await page.goto(`/library?search=${encodeURIComponent(prefix)}&sort=name`);
  const table = page.getByRole("table", { name: "Research components" });
  await expect(table.locator("tbody tr")).toHaveCount(30);
  const firstNames = await table.locator("tbody th").allTextContents();
  const scroll = page.getByRole("region", { name: "Research components rows" });
  expect(await scroll.evaluate(element => element.scrollHeight > element.clientHeight)).toBe(true);
  await scroll.focus(); await page.keyboard.press("End");
  await expect.poll(() => scroll.evaluate(element => element.scrollTop)).toBeGreaterThan(0);
  const late = await page.request.post("/api/research/components", { data: { definition: meaning(`${prefix} 15 later commit`) } });
  expect(late.status()).toBe(201);
  await page.getByRole("button", { name: "Next page" }).click();
  await expect(table.locator("tbody tr")).toHaveCount(16);
  const secondNames = await table.locator("tbody th").allTextContents();
  expect(new Set([...firstNames, ...secondNames]).size).toBe(46);
  expect(secondNames).not.toContain(`${prefix} 15 later commit`);
  await page.reload(); await expect(table.locator("tbody tr")).toHaveCount(16);
  expect(await table.locator("tbody th").allTextContents()).toEqual(secondNames);
  await page.goBack(); await expect(table.locator("tbody tr")).toHaveCount(30);
  await page.goForward(); await expect(table.locator("tbody tr")).toHaveCount(16);
  await page.getByRole("button", { name: "Refresh", exact: true }).click();
  await expect(table.locator("tbody tr")).toHaveCount(30);
  await expect(page.getByRole("button", { name: `${prefix} 15 later commit`, exact: true })).toBeVisible();
  await page.getByLabel("Meaning", { exact: true }).selectOption("blocked");
  await page.getByRole("button", { name: "Apply filters" }).click();
  await expect(table.locator("tbody tr")).toHaveCount(1);
  await expect(table.getByText("Blocked", { exact: true })).toBeVisible();
  await page.goto(`/library?definition_id=${created[1].working_id}`);
  await expect(page.getByRole("heading", { name: `${prefix} 01`, exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Version history", exact: true }).click();
  await expect(page.getByRole("table", { name: "Component version history" }).locator("tbody tr")).toHaveCount(2);
  const target = page.getByRole("link", { name: "Open in Signal research" });
  await expect(target).toHaveAttribute("href", `/signals?definition_id=${created[1].working_id}`);
  await target.click();
  await expect(page).toHaveURL(new RegExp(`definition_id=${created[1].working_id}`));
  await expect(page.getByRole("heading", { name: `${prefix} 01`, exact: true })).toBeVisible();
  await page.goto(`/library?search=${encodeURIComponent(prefix)}&sort=name`);
  await expect(table.locator("tbody tr")).toHaveCount(30);
  if (process.env.CONSOLE_RESEARCH_SCREENSHOTS) {
    mkdirSync(process.env.CONSOLE_RESEARCH_SCREENSHOTS, { recursive: true });
    await page.screenshot({ path: join(process.env.CONSOLE_RESEARCH_SCREENSHOTS, "library-desktop.png"), fullPage: true });
  }
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  if (process.env.CONSOLE_RESEARCH_SCREENSHOTS) await page.screenshot({ path: join(process.env.CONSOLE_RESEARCH_SCREENSHOTS, "library-mobile.png"), fullPage: true });
});
