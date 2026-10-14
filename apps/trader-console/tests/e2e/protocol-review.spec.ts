import { expect, test } from "@playwright/test";
import { readFileSync, writeFileSync } from "node:fs";

test("human prospective protocol approval survives reopening", async ({ page }) => {
  test.skip(process.env.PROTOCOL_CONSOLE_BROWSER !== "1", "Requires actual protocol review PostgreSQL/API campaign");
  const proposalId = process.env.PROTOCOL_CONSOLE_PROPOSAL_ID;
  const receiptPath = process.env.PROTOCOL_CONSOLE_RECEIPT;
  const phase = process.env.PROTOCOL_CONSOLE_PHASE;
  if (!proposalId || !receiptPath || !["approve", "reopen"].includes(phase ?? "")) throw new Error("Required protocol browser inputs are missing");
  await page.goto(`/research/protocols/${proposalId}`);
  await expect(page.getByRole("heading", { name: "Decide before the experiment runs" })).toBeVisible();
  await expect(page.getByText("Does the supplied behavior remain valid?", { exact: true })).toBeVisible();
  await expect(page.getByText("Approval does not execute an experiment or establish scientific validity.")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Execution budget and reproducibility" })).toBeVisible();
  if (phase === "approve") {
    await expect(page.getByRole("button", { name: "Approve exact proposal" })).toBeDisabled();
    await page.getByLabel("Decision rationale").fill("Approve the exact bounded design after reviewing its cost and Data assumptions.");
    const responsePromise = page.waitForResponse((response) => response.url().endsWith(`/api/protocol-proposals/${proposalId}/decisions`) && response.request().method() === "POST");
    await page.getByRole("button", { name: "Approve exact proposal" }).click();
    const response = await responsePromise;
    expect(response.status()).toBe(201);
    const receipt = await response.json();
    await expect(page.getByText(`Receipt: ${receipt.decision_id}`)).toBeVisible();
    writeFileSync(receiptPath, JSON.stringify(receipt));
    await page.reload();
    await expect(page.getByText(`Receipt: ${receipt.decision_id}`)).toBeVisible();
  } else {
    const receipt = JSON.parse(readFileSync(receiptPath, "utf8"));
    await expect(page.getByText(`Receipt: ${receipt.decision_id}`)).toBeVisible();
    await expect(page.getByText(receipt.rationale, { exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "Approve exact proposal" })).toHaveCount(0);
  }
});
