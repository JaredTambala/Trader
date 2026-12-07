/**
 * Real browser → HTTP → canonical Research services → guarded PostgreSQL.
 * The dedicated engineering fixture owns local Basic authentication and synthetic meanings.
 * Network interception drops one real committed reply; it never supplies fabricated responses.
 * No traces or credentials enter the retained visual evidence.
 */
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test, expect } from "@playwright/test";

function proposal(definition: Record<string, unknown>): Record<string, unknown> {
  const fields = ["name", "purpose", "kind", "operation", "parameters", "input_contract", "output_contract", "numeric_policy", "missing_policy", "children", "field_origins", "unresolved_fields"];
  return Object.fromEntries(Object.entries(definition).filter(([key]) => fields.includes(key)));
}

const runtime = process.env.CONSOLE_RESEARCH_RUNTIME;
const fixture = runtime ? JSON.parse(readFileSync(join(runtime, "fixture.json"), "utf8")) as { signal_id: string; allocation_id: string; checked: boolean } : null;
const credentials = runtime ? JSON.parse(readFileSync(join(runtime, "browser-auth.private.json"), "utf8")) as { username: string; password: string } : undefined;
test.use({ trace: "off", httpCredentials: credentials });
test.beforeEach(async ({ page }) => {
  test.skip(!runtime, "Requires the isolated real research API fixture");
  await page.setViewportSize({ width: 1440, height: 1000 });
  const selection = `/signals?definition_id=${fixture!.signal_id}`;
  await page.goto(selection);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByLabel("Message", { exact: true })).toBeVisible();
  await expect(page).toHaveURL(selection);
});

test("dialogue retains exact ordered Library ingredients after removal and refresh", async ({ page }) => {
  const library = await page.request.get("/api/library/components?kind=signal&sort=name&limit=30");
  expect(library.ok()).toBeTruthy();
  const { items } = await library.json();
  const momentum = items.find((item: { name: string }) => item.name === "momentum");
  const reversal = items.find((item: { name: string }) => item.name === "reversal");
  expect(momentum).toBeTruthy();
  expect(reversal).toBeTruthy();
  await page.goto("/signals");
  await page.getByRole("button", { name: "Add signal ingredient", exact: true }).click();
  await page.getByRole("button", { name: "Use momentum", exact: true }).click();
  await page.getByRole("button", { name: "Use reversal", exact: true }).click();
  await page.getByRole("button", { name: "Remove momentum", exact: true }).click();
  await page.getByRole("button", { name: "Use momentum", exact: true }).click();
  const response = page.waitForResponse(value => value.request().method() === "POST" && value.url().endsWith("/api/research/conversations"));
  await page.getByLabel("Message", { exact: true }).fill("Combine the selected signals with equal weights.");
  await page.getByLabel("Message", { exact: true }).press("Control+Enter");
  const saved = await response;
  expect(saved.status()).toBe(201);
  const expected = [reversal.definition_ref, momentum.definition_ref];
  expect(saved.request().postDataJSON().context.evidence_refs).toEqual(expected);
  const id = (await saved.json()).conversation.conversation_id;
  await expect(page).toHaveURL(new RegExp(`conversation_id=${id}`));
  await page.reload();
  const history = await page.request.get(`/api/research/conversations/${id}/turns`);
  const retained = await history.json();
  expect(retained.items[0].turn.context.evidence_refs).toEqual(expected);
  await expect(page.getByText("Combine the selected signals with equal weights.", { exact: true })).toBeVisible();
});

test("idea-first dialogue recovers a committed lost reply exactly once and reopens after refresh", async ({ page }) => {
  await page.goto("/signals");
  await expect(page.getByRole("heading", { name: "Start with a signal idea" })).toBeVisible();
  let retainedId = "";
  let originalKey = "";
  await page.route("**/api/research/conversations", async route => {
    originalKey = route.request().postDataJSON().operation_key;
    const real = await route.fetch();
    expect(real.status()).toBe(201);
    retainedId = (await real.json()).conversation.conversation_id;
    await route.abort("connectionreset");
  }, { times: 1 });
  await page.getByLabel("Message", { exact: true }).fill("Investigate a blend of sector momentum and short-term reversal.");
  await page.getByRole("button", { name: "Send", exact: true }).click();
  await expect(page.getByRole("button", { name: "Retry saved command" })).toBeVisible();
  await page.reload();
  const retry = page.waitForRequest(request => request.method() === "POST" && request.url().endsWith("/api/research/conversations"));
  await page.getByRole("button", { name: "Retry saved command" }).click();
  expect((await retry).postDataJSON().operation_key).toBe(originalKey);
  await expect(page).toHaveURL(new RegExp(`conversation_id=${retainedId}`));
  await expect(page.getByText("Saved · awaiting dispatch")).toBeVisible();
  const history = await page.request.get(`/api/research/conversations/${retainedId}/turns`);
  expect((await history.json()).items).toHaveLength(1);
  await page.reload();
  await expect(page.getByText("Investigate a blend of sector momentum and short-term reversal.", { exact: true })).toBeVisible();
  await page.getByLabel("Message", { exact: true }).focus();
  await page.keyboard.type("Explain how missing signals should behave.");
  await page.keyboard.press("Control+Enter");
  await expect(page.getByLabel("Message", { exact: true })).toBeFocused();
  await expect(page.getByText("Explain how missing signals should behave.", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Stop", exact: true }).click();
  await expect(page.getByText("Stop requested. The retained execution status will show its outcome.")).toBeVisible();
  await expect(page.getByText("Research in progress", { exact: true })).toHaveCount(0);
  if (process.env.CONSOLE_RESEARCH_SCREENSHOTS) await page.screenshot({ path: join(process.env.CONSOLE_RESEARCH_SCREENSHOTS, "dialogue-recovery.png"), fullPage: true });
});

test("exact meaning acceptance and bounded permission persist separately from adoption", async ({ page }) => {
  const original = await (await page.request.get(`/api/library/components/${fixture!.signal_id}`)).json();
  const definition = { ...proposal(original.definition), name: `Browser composite ${crypto.randomUUID().slice(0, 8)}` };
  const createdResponse = await page.request.post("/api/research/components", { data: { definition } });
  expect(createdResponse.status()).toBe(201);
  const created = await createdResponse.json();
  const workingId = created.working_id;
  const checked = await page.request.post(`/api/research/components/${workingId}/formal-checks`, { data: { definition_ref: created.definition_ref } });
  expect(checked.ok()).toBeTruthy();
  await page.goto(`/signals?definition_id=${workingId}`);
  await expect(page.getByRole("button", { name: "Accept meaning" })).toBeVisible();
  await page.getByText("Inspect checks and reference cases", { exact: true }).click();
  await expect(page.getByRole("table", { name: "Reference cases" })).toBeVisible();
  await page.getByLabel("Decision note", { exact: true }).fill("Synthetic browser operator: the declared conflict and missing-signal behavior matches the reviewed meaning.");
  await page.getByRole("button", { name: "Accept meaning" }).click();
  await expect(page.getByRole("button", { name: "Authorize checks" })).toBeVisible();
  await expect(page.getByText("Not adopted", { exact: true })).toBeVisible();
  await page.getByLabel("Maximum attempts").fill("2");
  await page.getByLabel("Seconds per attempt").fill("120");
  await page.getByLabel("Decision note", { exact: true }).fill("Synthetic browser operator: permit two bounded implementation checks.");
  await page.getByRole("button", { name: "Authorize checks" }).click();
  await expect(page.getByText(/Checks are authorized/)).toBeVisible();
  await page.reload();
  await expect(page.getByRole("button", { name: "Revoke permission" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Adopt checked version" })).toHaveCount(0);
  const state = await (await page.request.get(`/api/research/components/${workingId}`)).json();
  expect(state.meaning_receipt_id).toBeTruthy();
  expect(state.authorization_receipt_id).toBeTruthy();
  expect(state.adoption_receipt_id).toBeNull();
  const receipts = await (await page.request.get(`/api/research/components/${workingId}/receipts`)).json();
  expect(receipts.items.map((item: { command: { action: string } }) => item.command.action)).toEqual(["accept_meaning", "authorize_work"]);
  if (process.env.CONSOLE_RESEARCH_SCREENSHOTS) await page.screenshot({ path: join(process.env.CONSOLE_RESEARCH_SCREENSHOTS, "dialogue-review.png"), fullPage: true });
  const edited = await page.request.post(`/api/research/components/${workingId}/revisions`, { data: {
    operation_key: crypto.randomUUID(), expected_revision: state.revision, base_ref: state.definition_ref,
    rationale: "Synthetic browser operator adjusts the combined signal's weights.",
    definition: { ...definition, parameters: { weights: ["0.7", "0.3"] } },
  } });
  expect(edited.ok()).toBeTruthy();
  await page.reload();
  await expect(page.getByRole("button", { name: "Make this version current" })).toBeVisible();
  await expect(page.getByText("Not accepted for current work", { exact: true })).toBeVisible();
});

test("actual checked allocator outputs can be rejected and deliberately adopted after reopening", async ({ page }) => {
  test.skip(!fixture?.checked, "Requires actual managed-worker fixture qualification");
  const state = await (await page.request.get(`/api/research/components/${fixture!.allocation_id}`)).json();
  if (state.adoption_receipt_id) {
    const detail = await (await page.request.get(`/api/library/components/${fixture!.allocation_id}`)).json();
    const reset = await page.request.post(`/api/research/components/${fixture!.allocation_id}/decisions`, { data: {
      operation_key: crypto.randomUUID(), expected_revision: state.revision, action: "reject", definition_ref: state.definition_ref,
      implementation_ref: detail.item.implementation_ref, report_ref: detail.item.technical_report_ref,
      rationale: "Synthetic browser fixture deliberately reopens the checked decision for a repeated UI qualification.",
    } });
    expect(reset.ok()).toBeTruthy();
  }
  await page.goto(`/allocation?definition_id=${fixture!.allocation_id}`);
  await page.getByText("Inspect checks and reference cases", { exact: true }).click();
  await page.getByRole("button", { name: "Actual outputs", exact: true }).click();
  await expect(page.getByRole("table", { name: "Actual check outputs" })).toBeVisible();
  await page.getByLabel("Decision note", { exact: true }).fill("Synthetic browser operator: retain a rejection before reconsidering this same checked implementation.");
  const rejected = page.waitForResponse(response => response.request().method() === "POST" && response.url().endsWith("/decisions") && response.request().postDataJSON().action === "reject");
  await page.getByRole("button", { name: "Reject implementation" }).click();
  expect((await rejected).ok()).toBeTruthy();
  await expect(page.getByText("Decision saved.", { exact: true })).toBeVisible();
  await expect(page.getByText("Latest reviewed implementation rejected")).toBeVisible();
  await page.reload();
  await page.getByLabel("Decision note", { exact: true }).fill("Synthetic browser operator: reviewed actual capped weights and adopt the exact checked implementation for fixture reuse.");
  await page.getByRole("button", { name: "Adopt checked version" }).click();
  await expect(page.getByText("Adopted for reuse", { exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByText("Adopted for reuse", { exact: true })).toBeVisible();
});

test("signal examples retain raw ranks, conflict and missingness while a manual repair creates a new meaning", async ({ page }) => {
  const original = await (await page.request.get(`/api/library/components/${fixture!.signal_id}`)).json();
  const created = await (await page.request.post("/api/research/components", { data: { definition: {
    ...proposal(original.definition), name: `Signal walkthrough ${crypto.randomUUID().slice(0, 8)}`,
  } } })).json();
  await page.request.post(`/api/research/components/${created.working_id}/formal-checks`, { data: { definition_ref: created.definition_ref } });
  await page.goto(`/signals?definition_id=${created.working_id}`);
  await page.getByRole("button", { name: "Examples", exact: true }).click();
  await expect(page.getByRole("row", { name: "XLE 0.2 1 -0.2 -1 0.2" })).toBeVisible();
  await expect(page.getByRole("row", { name: "XLU 0.1 0 0.12 1 0.4" })).toBeVisible();
  await expect(page.getByRole("row", { name: "XLP -0.1 -1 0 0 -0.6" })).toBeVisible();
  await expect(page.getByText("Synthetic engineering fixture · independently specified expected behavior")).toBeVisible();
  await page.getByLabel("Scenario", { exact: true }).selectOption({ label: "Required input missing" });
  await expect(page.getByText("Signal unavailable", { exact: true })).toBeVisible();
  await expect(page.getByRole("table", { name: "Signal scores" })).toHaveCount(0);
  await page.getByLabel("Scenario", { exact: true }).selectOption({ label: "Incompatible input" });
  await expect(page.getByText("Invalid signal input", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Edit definition" }).click();
  await page.getByLabel("Weight for constituent 1", { exact: true }).fill("0.9");
  await page.getByLabel("Reason for this revision", { exact: true }).fill("Synthetic UI correction scenario deliberately proposes incompatible total weights.");
  await page.getByRole("button", { name: "Save new version" }).click();
  await expect(page.getByRole("button", { name: "Check definition" })).toBeVisible();
  await page.getByRole("button", { name: "Check definition" }).click();
  await expect(page.getByText("composite weights must be nonnegative and sum exactly to one", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Edit definition" }).click();
  await page.getByLabel("Weight for constituent 1", { exact: true }).fill("0.5");
  await page.getByLabel("Weight for constituent 2", { exact: true }).fill("0.5");
  await page.getByLabel("Reason for this revision", { exact: true }).fill("Synthetic operator explicitly repairs to equal constituent weights.");
  await page.getByRole("button", { name: "Save new version" }).click();
  await page.getByRole("button", { name: "Check definition" }).click();
  await expect(page.getByRole("button", { name: "Accept meaning" })).toBeVisible();
  await page.getByRole("button", { name: "Examples", exact: true }).click();
  await expect(page.getByRole("row", { name: "XLE 0.2 1 -0.2 -1 0" })).toBeVisible();
  await expect(page.getByText("Available score snapshot", { exact: true })).toBeVisible();
  const current = await (await page.request.get(`/api/research/components/${created.working_id}`)).json();
  expect(current.definition.parameters.weights).toEqual(["0.5", "0.5"]);
  expect(current.definition.field_origins.parameters.origin).toBe("operator_specified");
  expect(current.meaning_receipt_id).toBeNull();
  const predecessor = await (await page.request.get(`/api/library/components/${created.working_id}`)).json();
  expect(predecessor.definition.parameters.weights).toEqual(["0.6", "0.4"]);
  if (process.env.CONSOLE_RESEARCH_SCREENSHOTS) await page.screenshot({ path: join(process.env.CONSOLE_RESEARCH_SCREENSHOTS, "signal-reference.png"), fullPage: true });
});

test("allocation examples separate cash from unavailable input and retain a proportional successor", async ({ page }) => {
  const original = await (await page.request.get(`/api/library/components/${fixture!.allocation_id}`)).json();
  const created = await (await page.request.post("/api/research/components", { data: { definition: {
    ...proposal(original.definition), name: `Allocation walkthrough ${crypto.randomUUID().slice(0, 8)}`,
  } } })).json();
  await page.request.post(`/api/research/components/${created.working_id}/formal-checks`, { data: { definition_ref: created.definition_ref } });
  await page.goto(`/allocation?definition_id=${created.working_id}`);
  await page.getByRole("button", { name: "Target examples" }).click();
  await expect(page.getByText("Cash 20%", { exact: true })).toBeVisible();
  await expect(page.getByRole("row", { name: /XLE 0.2 Yes Yes 0.5 0.1 0.4/ })).toBeVisible();
  await page.getByLabel("Scenario", { exact: true }).selectOption({ label: "One eligible asset" });
  await expect(page.getByText("Cash 60%", { exact: true })).toBeVisible();
  await page.getByLabel("Scenario", { exact: true }).selectOption({ label: "No positive scores" });
  await expect(page.getByText("Cash 100%", { exact: true })).toBeVisible();
  await page.getByLabel("Scenario", { exact: true }).selectOption({ label: "Required input missing" });
  await expect(page.getByText("Allocation unavailable", { exact: true })).toBeVisible();
  await expect(page.getByRole("table", { name: "Allocation targets" })).toHaveCount(0);
  await page.getByLabel("Scenario", { exact: true }).selectOption({ label: "Infeasible full investment" });
  await expect(page.getByText("Allocation infeasible", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Edit definition" }).click();
  await page.getByLabel("Sizing", { exact: true }).selectOption("proportional");
  await page.getByLabel("Reason for this revision", { exact: true }).fill("Synthetic operator proposes proportional positive sizing for separate later comparison.");
  await page.getByRole("button", { name: "Save new version" }).click();
  await page.getByRole("button", { name: "Check definition" }).click();
  await expect(page.getByRole("button", { name: "Accept meaning" })).toBeVisible();
  await page.getByRole("button", { name: "Target examples" }).click();
  await expect(page.getByText("Cash 26.6666666667%", { exact: true })).toBeVisible();
  await expect(page.getByRole("row", { name: /XLE 0.2 Yes Yes 0.333333333333 0 0.333333333333/ })).toBeVisible();
  await expect(page.getByRole("row", { name: /XLU 0.4 Yes Yes 0.666666666667 0.266666666667 0.4/ })).toBeVisible();
  if (process.env.CONSOLE_RESEARCH_SCREENSHOTS) await page.screenshot({ path: join(process.env.CONSOLE_RESEARCH_SCREENSHOTS, "allocation-reference.png"), fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByText("Research conversation", { exact: true }).click();
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.getByRole("region", { name: "Allocation targets rows" }).focus();
  await page.keyboard.press("ArrowRight");
  if (process.env.CONSOLE_RESEARCH_SCREENSHOTS) await page.screenshot({ path: join(process.env.CONSOLE_RESEARCH_SCREENSHOTS, "allocation-mobile.png"), fullPage: true });
});
