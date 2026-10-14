import { readFileSync, writeFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";

async function command(page: Page, button: string, path: string, status = 201) {
  const pending = page.waitForResponse((response) => new URL(response.url()).pathname === path && response.request().method() === "POST");
  await page.getByRole("button", { name: button, exact: true }).click();
  const response = await pending;
  expect(response.status(), await response.text()).toBe(status);
  return response.json();
}

test("a human authors exact research, runs it and retains an honest decision after restart", async ({ page }) => {
  test.skip(process.env.MANUAL_CONSOLE_BROWSER !== "1", "Requires guarded real PostgreSQL/API/worker campaign");
  test.setTimeout(120_000);
  page.setDefaultTimeout(15_000);
  const phase = process.env.MANUAL_CONSOLE_PHASE;
  const receiptPath = process.env.MANUAL_CONSOLE_RECEIPT!;
  const inputs = JSON.parse(readFileSync(process.env.MANUAL_CONSOLE_INPUTS!, "utf8"));
  if (phase === "author") {
    await page.goto("/research");
    const fields: Record<string, string> = {
      "Research question": "Does maintained Bollinger re-entry produce a bounded executable exploratory result after costs?",
      "Expected mechanism": "Lower-band re-entry identifies a temporary reversal; this fixture tests execution, not generalization.",
      "What would falsify the hypothesis?": "Reject advancement without independent review and out-of-sample evidence.",
      "Universe": "One declared crypto fixture instrument", "Timeframe": "1Min", "Asset class (optional)": "crypto",
      "Scope start (UTC ISO 8601)": inputs.start, "Scope end (UTC ISO 8601)": inputs.end,
      "Source policy (optional)": inputs.source, "Symbols 1 (comma separated)": inputs.symbol,
      "Asset class 1": "crypto", "Timeframe 1": "1Min", "Start (UTC ISO 8601) 1": inputs.start,
      "End (UTC ISO 8601) 1": inputs.end, "Source (optional) 1": inputs.source,
      "Strategy intent": "Reuse the independently admitted maintained Bollinger implementation with period 3 and one unit.",
      "Risk controls intent": "Use the maintained maximum-orders filter with limit 2.",
      "Expected evidence (one item per line)": "Actual orders and fills\nExact reproducible artifact lineage",
      "Assumptions (one item per line)": "Deterministic fixture bars\nExploratory evidence only",
      "Next action if supports": "Seek independent review before considering advancement.",
      "Next action if falsified": "Reject advancement and retain the reason.",
      "Next action if inconclusive": "Refine with independent data.",
    };
    for (const [name, value] of Object.entries(fields)) await page.getByRole("textbox", { name, exact: true }).fill(value);
    const proposed = await command(page, "Save proposed revision", "/api/hypothesis-briefs");
    const accepted = await command(page, "Accept saved hypothesis", "/api/hypothesis-briefs");
    await page.getByRole("link", { name: "Create candidate from this revision", exact: true }).click();
    await page.getByRole("combobox", { name: "Saved Data scope", exact: true }).selectOption(inputs.saved_scope.saved_scope_id);
    await page.getByRole("combobox", { name: "Strategy", exact: true }).selectOption(inputs.strategy_id);
    await page.getByRole("combobox", { name: "Risk manager 1", exact: true }).selectOption(inputs.risk_id);
    await page.getByRole("textbox", { name: /^Strategy required portfolio mode/ }).fill("per_symbol_independent");
    await page.getByRole("textbox", { name: /^Strategy required capabilities/ }).fill("missing_required_capability");
    await page.getByRole("textbox", { name: /^Risk manager 1 required portfolio mode/ }).fill("per_symbol_independent");
    await page.getByRole("textbox", { name: /^Risk manager 1 required capabilities/ }).fill("order_count_limit");
    const blocked = await command(page, "Compare exact selections", "/api/strategy-candidates/comparisons");
    expect(blocked.eligible).toBe(false);
    await expect(page.getByRole("button", { name: "Create reviewed candidate", exact: true })).toBeDisabled();
    await page.getByRole("textbox", { name: /^Strategy required capabilities/ }).fill("bollinger_band");
    const comparison = await command(page, "Compare exact selections", "/api/strategy-candidates/comparisons");
    expect(comparison.eligible).toBe(true);
    const alteredScope = structuredClone(comparison.inputs);
    alteredScope.data_scope.fingerprint = "0".repeat(64);
    const scopeRejected = await page.request.post("/api/strategy-candidates/comparisons", { data: alteredScope });
    expect(scopeRejected.status()).toBe(409);
    const alteredAdmission = structuredClone(comparison.inputs);
    alteredAdmission.strategy.validation_payload_sha256 = "0".repeat(64);
    const admissionRejected = await page.request.post("/api/strategy-candidates/comparisons", { data: alteredAdmission });
    expect(admissionRejected.status()).toBe(409);
    await page.getByLabel("What decision should the experiment inform?", { exact: true }).fill("Decide whether this exploratory run justifies independent review; do not advance without it.");
    const created = await command(page, "Create reviewed candidate", "/api/strategy-candidates");
    const candidate = created.candidate;
    await page.getByLabel("Commission per order (USD)", { exact: true }).fill("0.25");
    await page.getByLabel("Slippage (basis points)", { exact: true }).fill("1");
    await page.getByLabel("Maximum bars", { exact: true }).fill("8");
    await page.getByRole("checkbox", { name: "I intend one exploratory backtest, with no confirmatory claim." }).check();
    const proposal = await command(page, "Create prospective proposal", `/api/strategy-candidates/${candidate.candidate_id}/protocol-proposals`);
    await expect(page.getByRole("button", { name: "Run this approved candidate", exact: true })).toBeDisabled();
    await page.getByRole("link", { name: "Review and decide on this proposal", exact: true }).click();
    await page.getByLabel("Decision rationale", { exact: true }).fill("Approve one exploratory replay with the displayed exact Data, costs and candidate; no confirmatory claim.");
    const approval = await command(page, "Approve exact proposal", `/api/protocol-proposals/${proposal.proposal_id}/decisions`);
    await page.getByRole("link", { name: "Return to candidate and execution", exact: true }).click();
    const execution = await command(page, "Run this approved candidate", `/api/strategy-candidates/${candidate.candidate_id}/executions`);
    expect(execution.status).toBe("queued");
    const retryBody = { candidate_sha256: candidate.candidate.payload_sha256, proposal_id: proposal.proposal_id,
      proposal_sha256: proposal.proposal_sha256, approved_protocol_id: approval.protocol_id, approved_protocol_sha256: approval.protocol_sha256 };
    const retry = await page.request.post(`/api/strategy-candidates/${candidate.candidate_id}/executions`, { data: retryBody });
    expect(retry.status()).toBe(200);
    expect((await retry.json()).job_id).toBe(execution.job_id);
    const alteredReplay = await page.request.post(`/api/strategy-candidates/${candidate.candidate_id}/executions`, { data: { ...retryBody, candidate_sha256: "0".repeat(64) } });
    expect(alteredReplay.status()).toBe(409);
    writeFileSync(receiptPath, JSON.stringify({ proposed, accepted, comparison, candidate, proposal, approval, execution,
      candidateUrl: page.url(), blockedCapability: true, alteredScopeRejected: true, alteredAdmissionRejected: true,
      exactReplayPreserved: true, alteredReplayRejected: true }));
  } else {
    const receipt = JSON.parse(readFileSync(receiptPath, "utf8"));
    await page.goto(receipt.candidateUrl);
    await expect(page.getByRole("heading", { name: "Execution: succeeded", exact: true })).toBeVisible();
    await page.getByRole("link", { name: "Review this exact backtest run", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Understand one run", exact: true })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Choose what happens next", exact: true })).toBeVisible();
    if (phase === "review") {
      await expect(page.getByText("Independent scientific review: Not assessed", { exact: true })).toBeVisible();
      await page.getByLabel("Next decision outcome", { exact: true }).selectOption("reject");
      await page.getByLabel("Decision rationale", { exact: true }).fill("Reject advancement: the actual exploratory run is reproducible, but independent scientific review is absent.");
      await page.getByLabel("Decision limitations", { exact: true }).fill("Deterministic fixture window\nNo independent scientific review or out-of-sample claim");
      const runId = new URL(page.url()).searchParams.get("run_id")!;
      const decision = await command(page, "Record decision", `/api/runs/${runId}/next-decisions`);
      expect(decision.outcome).toBe("reject");
      writeFileSync(receiptPath, JSON.stringify({ ...receipt, run_id: runId, decision, runUrl: page.url() }));
    } else {
      await expect(page.getByText(receipt.decision.rationale, { exact: true })).toBeVisible();
      await expect(page.getByText(receipt.decision.artifact_id, { exact: true })).toBeVisible();
      await page.goto(`/research?brief_id=${encodeURIComponent(receipt.accepted.hypothesis_brief.brief_id)}&revision=2`);
      await expect(page.getByRole("heading", { name: "Revision 2 · accepted", exact: true })).toBeVisible();
    }
  }
});
