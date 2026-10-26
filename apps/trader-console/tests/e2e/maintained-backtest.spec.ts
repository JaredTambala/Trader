/** Browser workflow contract against the explicitly provisioned API, worker and database.
 * Guarantees maintained configuration, native invalid-input blocking and retained outcome review.
 * The campaign supplies declared fixtures; it does not qualify live trading or broker behavior.
 */
import { test, expect } from "@playwright/test";
import fs from "node:fs";

test("maintained backtest uses actual API, worker and retained outcome projections", async ({ page }) => {
  test.skip(process.env.BACKTEST_QUALIFICATION_REQUIRED !== "1");
  const input = JSON.parse(fs.readFileSync(process.env.BACKTEST_QUALIFICATION_INPUTS!, "utf8"));
  const receiptPath = process.env.BACKTEST_QUALIFICATION_RECEIPT!;
  if (process.env.BACKTEST_QUALIFICATION_PHASE === "author") {
    await page.goto(`/backtests/new?saved_scope_id=${input.scope.saved_scope_id}`);
    await expect(page.getByRole("heading", { name: "Define and run a local backtest" })).toBeVisible();
    await page.getByRole("combobox", { name: "Strategy profile" }).selectOption("bollinger_band");
    await page.getByRole("combobox", { name: "Risk profile" }).selectOption("max_orders_per_run");
    await page.getByRole("spinbutton", { name: "limit", exact: true }).fill("10");
    await page.getByRole("spinbutton", { name: "period", exact: true }).fill("3");
    await page.getByRole("spinbutton", { name: "stddev_multiplier", exact: true }).fill("1");
    await page.getByRole("spinbutton", { name: "target_qty_when_long", exact: true }).fill("1");
    await expect(page.getByRole("textbox", { name: "Strategy implementation lineage JSON" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Run preflight" })).toBeDisabled();
    await page.getByRole("button", { name: "Validate and admit strategy", exact: true }).click();
    await expect(page.getByText("Strategy admitted", { exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Validate and admit risk manager", exact: true }).click();
    await expect(page.getByText("Risk manager admitted", { exact: true })).toBeVisible();
    await page.getByRole("spinbutton", { name: "period", exact: true }).fill("0");
    await page.getByRole("button", { name: "Run preflight" }).click();
    expect(await page.getByRole("spinbutton", { name: "period", exact: true }).evaluate((input: HTMLInputElement) => input.validity.rangeUnderflow)).toBe(true);
    await expect(page.getByRole("button", { name: "Save immutable definition" })).toBeDisabled();
    await page.getByRole("spinbutton", { name: "period", exact: true }).fill("3");
    await page.getByRole("button", { name: "Run preflight" }).click();
    await expect(page.getByText("Preflight passed. Save the immutable definition to submit it.", { exact: true })).toBeVisible();
    const definitionResponse = page.waitForResponse(response => response.url().endsWith("/api/backtests/definitions") && response.request().method() === "POST");
    await page.getByRole("button", { name: "Save immutable definition" }).click();
    const definition = await (await definitionResponse).json();
    const executionResponse = page.waitForResponse(response => response.url().endsWith("/api/backtests/executions") && response.request().method() === "POST");
    await page.getByRole("button", { name: "Submit execution" }).click();
    const execution = await (await executionResponse).json();
    await expect(page.getByRole("heading", { name: "Queued", exact: true })).toBeVisible();
    const observed = await page.waitForResponse(response => response.url().endsWith(`/api/backtests/executions/${execution.execution_id}`));
    expect((await observed.json()).status).toBe("queued");
    fs.writeFileSync(receiptPath, JSON.stringify({ definition, execution }));
    return;
  }
  const receipt = JSON.parse(fs.readFileSync(receiptPath, "utf8"));
  for (const [name, value] of Object.entries(receipt.matrix)) {
    const record = value as { execution: { execution_id: string; run_id: string; status: string } };
    await page.goto(`/backtests/new?execution_id=${record.execution.execution_id}`);
    const label = record.execution.status.charAt(0).toUpperCase() + record.execution.status.slice(1);
    await expect(page.getByRole("heading", { name: label, exact: true })).toBeVisible();
    await page.getByRole("link", { name: "Open run review" }).click();
    if (name === "partial" || name === "failed") {
      await expect(page.getByText(`No published run was found for ${record.execution.run_id}`, { exact: true })).toBeVisible();
      await expect(page.getByRole("heading", { name: "Scoped result summary" })).toHaveCount(0);
      continue;
    }
    await expect(page.getByRole("heading", { name: "Understand one run" })).toBeVisible();
    await expect(page.getByText(record.execution.run_id, { exact: true }).first()).toBeVisible();
    await expect(page.getByText("Scope fingerprint", { exact: true })).toBeVisible();
    if (name === "transformed") await expect(page.getByText("transformed", { exact: true }).first()).toBeVisible();
    if (name === "risk_block" || name === "early_block") await expect(page.getByText("rejected", { exact: true }).first()).toBeVisible();
  }
});
