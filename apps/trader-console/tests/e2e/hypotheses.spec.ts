import { readFileSync, writeFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";
import type { components } from "../../src/generated/api";

type BriefResponse = components["schemas"]["HypothesisBriefResponse"];
type Receipt = { revisions: [BriefResponse, BriefResponse, BriefResponse]; rejectedMissingFalsifier: boolean; rejectedContradictoryScope: boolean };
const originalFalsifier = "Reject if the untouched holdout net return is non-positive after costs.";
const revisedFalsifier = "Reject if the next independent holdout net return is non-positive after costs.";

async function fillIntent(page: Page) {
  await page.getByRole("textbox", { name: "Research question", exact: true }).fill("Does a bounded momentum effect persist after costs?");
  await page.getByRole("textbox", { name: "Expected mechanism", exact: true }).fill("Delayed response to public information creates continuation.");
  await page.getByRole("textbox", { name: "Universe", exact: true }).fill("Liquid US equities");
  await page.getByRole("textbox", { name: "Timeframe", exact: true }).fill("1D");
  await page.getByRole("textbox", { name: "Scope start (UTC ISO 8601)", exact: true }).fill("2024-01-01T00:00:00Z");
  await page.getByRole("textbox", { name: "Scope end (UTC ISO 8601)", exact: true }).fill("2024-06-30T00:00:00Z");
  await page.getByRole("textbox", { name: "Asset class (optional)", exact: true }).fill("equity");
  await page.getByRole("textbox", { name: "Source policy (optional)", exact: true }).fill("approved_provider");
  await page.getByRole("button", { name: "Add data requirement", exact: true }).click();
  for (const [index, symbol] of [[1, "AAPL"], [2, "MSFT"]] as const) {
    await page.getByRole("textbox", { name: `Symbols ${index} (comma separated)`, exact: true }).fill(symbol);
    await page.getByRole("textbox", { name: `Asset class ${index}`, exact: true }).fill("equity");
    await page.getByRole("textbox", { name: `Timeframe ${index}`, exact: true }).fill("1D");
    await page.getByRole("textbox", { name: `Start (UTC ISO 8601) ${index}`, exact: true }).fill("2024-01-01T00:00:00Z");
    await page.getByRole("textbox", { name: `End (UTC ISO 8601) ${index}`, exact: true }).fill("2024-06-30T00:00:00Z");
    await page.getByRole("textbox", { name: `Source (optional) ${index}`, exact: true }).fill("approved_provider");
  }
  await page.getByRole("textbox", { name: "Strategy intent", exact: true }).fill("Use admitted momentum implementation with fixed lookback.");
  await page.getByRole("textbox", { name: "Risk controls intent", exact: true }).fill("Cap position size and enforce declared loss limits.");
  await page.getByRole("textbox", { name: "Expected evidence (one item per line)", exact: true }).fill("Net return after declared costs\nDrawdown and turnover");
  await page.getByRole("textbox", { name: "Assumptions (one item per line)", exact: true }).fill("Point-in-time bars\nDeclared fill model");
  await page.getByRole("textbox", { name: "Next action if supports", exact: true }).fill("Seek independent evaluation.");
  await page.getByRole("textbox", { name: "Next action if falsified", exact: true }).fill("Reject and retain the contradictory evidence.");
  await page.getByRole("textbox", { name: "Next action if inconclusive", exact: true }).fill("Refine before another experiment.");
}

async function submit(page: Page, button: string, expectedStatus = 201): Promise<BriefResponse> {
  const response = page.waitForResponse((item) => new URL(item.url()).pathname === "/api/hypothesis-briefs" && item.request().method() === "POST");
  await page.getByRole("button", { name: button, exact: true }).click();
  const actual = await response;
  expect(actual.status()).toBe(expectedStatus);
  return await actual.json();
}

test("human hypothesis intent retains exact accepted revisions after API restart", async ({ page }) => {
  const required = process.env.HYPOTHESIS_CONSOLE_REQUIRED === "1";
  test.skip(!required && process.env.HYPOTHESIS_CONSOLE_BROWSER !== "1", "Dedicated guarded PostgreSQL hypothesis journey only");
  const phase = process.env.HYPOTHESIS_CONSOLE_PHASE;
  const receiptPath = process.env.HYPOTHESIS_CONSOLE_RECEIPT;
  expect(["create", "reopen"]).toContain(phase);
  expect(receiptPath).toBeTruthy();
  test.setTimeout(90_000);

  if (phase === "create") {
    let submittedCount = 0;
    page.on("request", (request) => {
      if (new URL(request.url()).pathname === "/api/hypothesis-briefs" && request.method() === "POST") submittedCount += 1;
    });
    await page.goto("/research");
    await expect(page.getByRole("heading", { name: "What would change your mind?" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Save proposed revision", exact: true })).toBeEnabled();
    await fillIntent(page);
    await page.getByRole("button", { name: "Save proposed revision", exact: true }).click();
    const falsifier = page.getByRole("textbox", { name: "What would falsify the hypothesis?", exact: true });
    expect(await falsifier.evaluate((element) => (element as HTMLTextAreaElement).validity.valueMissing)).toBe(true);
    expect(submittedCount).toBe(0);
    await falsifier.fill(originalFalsifier);
    await page.getByRole("textbox", { name: "Excluded symbols (optional, comma separated)", exact: true }).fill("AAPL");
    await submit(page, "Save proposed revision", 422);
    await expect(page.getByRole("alert").filter({ hasText: "contradicts excluded scope symbols" })).toBeVisible();
    await page.getByRole("textbox", { name: "Excluded symbols (optional, comma separated)", exact: true }).fill("");
    const proposed = await submit(page, "Save proposed revision");
    await expect(page.getByRole("heading", { name: "Revision 1 · proposed", exact: true })).toBeVisible();
    expect(proposed.hypothesis_brief.data_requirements).toHaveLength(2);
    expect(proposed.hypothesis_brief.actor).toBe("human:brief-browser");
    const accepted = await submit(page, "Accept saved hypothesis");
    await expect(page.getByRole("heading", { name: "Revision 2 · accepted", exact: true })).toBeVisible();
    expect(accepted.hypothesis_brief.supersedes_id).toBe(proposed.hypothesis_brief.artifact_id);
    expect(accepted.hypothesis_brief.data_requirements).toEqual(proposed.hypothesis_brief.data_requirements);
    expect(accepted.downstream_handoff.brief_ref.artifact_id).toBe(accepted.hypothesis_brief.artifact_id);
    await falsifier.fill(revisedFalsifier);
    await expect(page.getByRole("button", { name: "Accept saved hypothesis", exact: true })).toBeDisabled();
    const revised = await submit(page, "Save proposed revision");
    await expect(page.getByRole("heading", { name: "Revision 3 · proposed", exact: true })).toBeVisible();
    expect(revised.hypothesis_brief.supersedes_id).toBe(accepted.hypothesis_brief.artifact_id);
    expect(revised.hypothesis_brief.data_requirements).toEqual(proposed.hypothesis_brief.data_requirements);
    await page.getByRole("button", { name: "Previous revision", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Revision 2 · accepted", exact: true })).toBeVisible();
    await expect(falsifier).toHaveValue(originalFalsifier);
    await expect(falsifier).toBeDisabled();
    await expect(page.getByText(`Reference: ${accepted.hypothesis_brief.artifact_id}`, { exact: false })).toBeVisible();
    await page.reload();
    await expect(page.getByRole("heading", { name: "Revision 2 · accepted", exact: true })).toBeVisible();
    await expect(falsifier).toHaveValue(originalFalsifier);
    writeFileSync(receiptPath!, JSON.stringify({ revisions: [proposed, accepted, revised], rejectedMissingFalsifier: true, rejectedContradictoryScope: true } satisfies Receipt));
  } else {
    const receipt = JSON.parse(readFileSync(receiptPath!, "utf8")) as Receipt;
    const [proposed, accepted, revised] = receipt.revisions;
    await page.goto(`/research?brief_id=${encodeURIComponent(accepted.hypothesis_brief.brief_id)}&revision=2`);
    await expect(page.getByRole("heading", { name: "Revision 2 · accepted", exact: true })).toBeVisible();
    await expect(page.getByRole("textbox", { name: "What would falsify the hypothesis?", exact: true })).toHaveValue(originalFalsifier);
    await expect(page.getByText(`Reference: ${accepted.hypothesis_brief.artifact_id}`, { exact: false })).toBeVisible();
    await expect(page.getByRole("textbox", { name: "Symbols 2 (comma separated)", exact: true })).toHaveValue("MSFT");
    await page.getByRole("button", { name: "Previous revision", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Revision 1 · proposed", exact: true })).toBeVisible();
    await expect(page.getByText(`Reference: ${proposed.hypothesis_brief.artifact_id}`, { exact: false })).toBeVisible();
    await page.getByRole("button", { name: "Open latest revision", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Revision 3 · proposed", exact: true })).toBeVisible();
    await expect(page.getByText(`Reference: ${revised.hypothesis_brief.artifact_id}`, { exact: false })).toBeVisible();
    await expect(page.getByRole("textbox", { name: "What would falsify the hypothesis?", exact: true })).toHaveValue(revisedFalsifier);
  }
});
