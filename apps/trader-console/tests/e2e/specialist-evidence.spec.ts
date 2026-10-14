import { expect, test } from "@playwright/test";

test("persisted specialist branches retain exact evidence through restart", async ({ page }) => {
  test.skip(process.env.SPECIALIST_CONSOLE_BROWSER !== "1", "Dedicated persisted specialist campaign only");
  await page.goto("/agents/specialist-console-persisted");
  await expect(page.getByRole("heading", { name: "Research workspace" })).toBeVisible();
  await expect(page.getByText("Deterministic specialist Console qualification; no real model execution.", { exact: true })).toBeVisible();
  for (const branch of ["data-ready", "data-partial", "data-blocked", "strategy-reused", "strategy-adapted", "strategy-authored", "strategy-failed"]) {
    await expect(page.getByText(new RegExp(`^(data_research|strategy_engineering) · ${branch}:1$`))).toBeVisible();
  }
  for (const mode of ["reused", "adapted", "authored", "failed admission"]) {
    await expect(page.getByText(`Construction: ${mode}`, { exact: true })).toBeVisible();
  }
  const progress = page.locator("section").filter({ has: page.getByRole("heading", { name: "Specialist progress" }) });
  await expect(progress.getByText("digest", { exact: false }).first()).toBeVisible();
  const phase = process.env.SPECIALIST_CONSOLE_PHASE;
  if (phase === "stale" || phase === "missing" || phase === "incompatible") {
    await expect(progress.getByText(phase, { exact: true }).first()).toBeVisible();
    await expect(progress.getByText("Blocker: Exact canonical specialist evidence is missing, stale or incompatible.").first()).toBeVisible();
  } else {
    await expect(progress.getByText("complete", { exact: true }).first()).toBeVisible();
    await expect(progress.getByText("partial", { exact: true })).toBeVisible();
    await expect(progress.getByText("blocked", { exact: true })).toBeVisible();
    await expect(progress.getByText("failed", { exact: true })).toBeVisible();
  }
  await page.reload();
  await expect(page.getByText("Construction: reused", { exact: true })).toBeVisible();
});
