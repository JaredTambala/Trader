/** Exercise a single reviewed browser stage on the retained real-model campaign.
 * No mocked responses or seeded artifacts. A separate invocation drains model work.
 */
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { test, expect, type Page, type Response } from "@playwright/test";

const runtime = process.env.CONSOLE_MODEL_RUNTIME;
const inputPath = process.env.CONSOLE_MODEL_BROWSER_STAGE;
const input = inputPath ? JSON.parse(readFileSync(inputPath, "utf8")) as {
  label: string;
  action: "inspect" | "reopen" | "queue_idea" | "queue_answer" | "queue_execute" | "accept_meaning"
    | "authorize_work" | "reject" | "adopt" | "manual_revision" | "stop" | "lost_reply";
  conversation_id?: string;
  definition_id?: string;
  working_id?: string;
  question_role?: "quant_methods_agent";
  attempt_id?: string;
  previous_label?: string;
  lookback_sessions?: number;
  sizing?: "equal" | "proportional";
  workspace: "signals" | "allocation";
  text?: string;
  attempts?: number;
  seconds?: number;
} : null;
const auth = runtime ? JSON.parse(readFileSync(join(runtime, "browser-auth.private.json"), "utf8")) as { username: string; password: string } : undefined;
test.use({ trace: "off", httpCredentials: auth });
test.skip(!runtime || !input, "Explicit retained model campaign and reviewed stage required");

function conversationPost(response: Response): boolean {
  return response.request().method() === "POST"
    && /\/api\/research\/conversations(?:\/[^/]+\/turns)?$/.test(new URL(response.url()).pathname);
}

async function read(page: Page, path: string) {
  const response = await page.request.get(path);
  expect(response.ok()).toBeTruthy();
  return response.json();
}

test("real browser authoring stage", async ({ page }) => {
  const stage = input!;
  if (!/^[a-z0-9-]+$/.test(stage.label)) throw new Error("Invalid retained browser label");
  const reportPath = join(runtime!, `${stage.label}.json`);
  if (existsSync(reportPath)) throw new Error("Retain the previous result. Select a new evidence label.");
  const campaign = JSON.parse(readFileSync(join(runtime!, "console-session.json"), "utf8"));
  const evidence: Record<string, unknown> = { action: stage.action, source_sha256: campaign.source_sha256,
    frontend: campaign.frontend, surface: campaign.surface, browser_dispatches_model: false, status: "failed" };
  const consoleMessages: Record<string, number> = {};
  const failedRequests: Array<{ path: string; status: number }> = [];
  page.on("console", message => {
    if (["error", "warning"].includes(message.type())) {
      const key = message.text().includes("two children with the same key") ? "duplicate_react_key" : message.type();
      consoleMessages[key] = (consoleMessages[key] ?? 0) + 1;
    }
  });
  page.on("pageerror", () => { consoleMessages.pageerror = (consoleMessages.pageerror ?? 0) + 1; });
  page.on("response", response => {
    const url = new URL(response.url());
    if (url.pathname.startsWith("/api/") && response.status() >= 400) failedRequests.push({ path: url.pathname, status: response.status() });
  });
  try {
    await page.goto("/api/authentication?sign_in=true");
    const query = new URLSearchParams();
    if (stage.conversation_id) query.set("conversation_id", stage.conversation_id);
    if (stage.definition_id) query.set("definition_id", stage.definition_id);
    await page.goto(`/${stage.workspace}?${query}`);
    await expect(page.getByRole("region", { name: "Research dialogue" })).toBeVisible();

    if (stage.action === "inspect" || stage.action === "reopen") {
      if (!stage.conversation_id) throw new Error("Inspect requires an exact retained conversation");
      const base = `/api/research/conversations/${stage.conversation_id}`;
      const before = await page.request.get(base);
      expect(before.ok()).toBeTruthy();
      const apiBootID = before.headers()["x-trader-qualification-boot"];
      expect(apiBootID).toMatch(/^[0-9a-f]{32}$/);
      evidence.api_boot_id = apiBootID;
      evidence.before = await before.json();
      await expect(page.getByRole("textbox", { name: "Message", exact: true })).toBeVisible();
      await page.reload();
      const after = await page.request.get(base);
      expect(after.ok()).toBeTruthy();
      expect(after.headers()["x-trader-qualification-boot"]).toBe(apiBootID);
      expect(await after.json()).toEqual(evidence.before);
      const history = await page.request.get(base + "/turns?limit=1");
      expect(history.ok()).toBeTruthy();
      const first = await history.json();
      if (first.next_after_sequence) {
        const second = await page.request.get(base + `/turns?limit=1&after_sequence=${first.next_after_sequence}`);
        expect(second.ok()).toBeTruthy();
        const secondPage = await second.json();
        expect(secondPage.items[0].turn.sequence).toBeGreaterThan(first.items[0].turn.sequence);
        evidence.history_second_page = secondPage;
      }
      if (stage.question_role) {
        const history = await page.request.get(base + "/turns?limit=100");
        expect(history.ok()).toBeTruthy();
        const recorded = (await history.json()).items.find((item: {
          turn: { question?: { owner_role: string; question_id: string } };
        }) => item.turn.question?.owner_role === stage.question_role);
        expect(recorded?.turn.question?.question_id).toBeTruthy();
        await expect(page.getByText("Question from Quantitative Methods", { exact: true })).toBeVisible();
        evidence.question_id = recorded.turn.question.question_id;
      }
      evidence.history_first_page = first;
      if (stage.definition_id) {
        await page.getByRole("button", { name: "Examples", exact: true }).click();
        await expect(page.getByRole("table").first()).toBeVisible();
      }
      if (stage.action === "reopen") {
        if (!stage.previous_label || !/^[a-z0-9-]+$/.test(stage.previous_label)) {
          throw new Error("Reopen requires the previous browser inspection label");
        }
        const previous = JSON.parse(readFileSync(join(runtime!, `${stage.previous_label}.json`), "utf8"));
        expect(previous.status).toBe("retained_for_review");
        expect(previous.source_sha256).toBe(evidence.source_sha256);
        expect(previous.frontend).toEqual(evidence.frontend);
        expect(previous.api_boot_id).not.toBe(apiBootID);
        expect(previous.before).toEqual(evidence.before);
        expect(previous.history_first_page).toEqual(evidence.history_first_page);
        expect(previous.history_second_page).toEqual(evidence.history_second_page);
        evidence.previous_label = stage.previous_label;
      }
    } else if (stage.action === "stop") {
      if (!stage.conversation_id || !stage.attempt_id) throw new Error("Stop requires the exact active attempt");
      const base = `/api/research/conversations/${stage.conversation_id}`;
      const prior = await read(page, base);
      expect(prior.active_attempt?.attempt_id).toBe(stage.attempt_id);
      expect(["reserved", "running", "ambiguous"]).toContain(prior.active_attempt?.status);
      const stopped = page.waitForResponse(conversationPost);
      await page.getByRole("button", { name: "Stop", exact: true }).click();
      const response = await stopped;
      expect(response.ok()).toBeTruthy();
      const saved = await response.json();
      expect(saved.receipt.disposition).toBe("stop_requested");
      expect(saved.conversation.active_attempt?.attempt_id).toBe(stage.attempt_id);
      expect(saved.conversation.active_attempt?.stop_requested).toBe(true);
      evidence.receipt = saved.receipt;
      evidence.active_attempt = saved.conversation.active_attempt;
    } else if (stage.action === "lost_reply") {
      if (!stage.text?.trim() || stage.conversation_id) throw new Error("Supply a reviewed new idea for the lost reply");
      const beforePath = "/api/research/conversations";
      let committed: { receipt: { turn_id: string }; conversation: { conversation_id: string } } | undefined;
      let originalBody: unknown;
      await page.route(`**${beforePath}`, async route => {
        originalBody = route.request().postDataJSON();
        const accepted = await route.fetch();
        expect(accepted.status()).toBe(201);
        committed = await accepted.json();
        await route.abort("connectionreset");
      }, { times: 1 });
      await page.getByRole("textbox", { name: "Message", exact: true }).fill(stage.text);
      await page.getByRole("button", { name: "Send", exact: true }).click();
      await expect(page.getByRole("button", { name: "Retry saved command" })).toBeVisible();
      await page.reload();
      const retried = page.waitForResponse(conversationPost);
      await page.getByRole("button", { name: "Retry saved command" }).click();
      const response = await retried;
      expect(response.ok()).toBeTruthy();
      expect(response.request().postDataJSON()).toEqual(originalBody);
      const observed = await response.json();
      expect(observed.receipt).toEqual(committed?.receipt);
      const conversation = committed?.conversation.conversation_id;
      expect(observed.conversation.conversation_id).toBe(conversation);
      const history = await read(page, `${beforePath}/${conversation}/turns`);
      expect(history.items).toHaveLength(1);
      expect(history.items[0].turn.turn_id).toBe(committed?.receipt.turn_id);
      evidence.conversation_id = conversation;
      evidence.turn_id = committed?.receipt.turn_id;
      evidence.receipt = observed.receipt;
    } else if (stage.action === "manual_revision") {
      if (!stage.definition_id || !stage.working_id || !stage.text?.trim()) {
        throw new Error("Manual revision requires exact selected version and rationale");
      }
      const base = `/api/research/components/${stage.working_id}`;
      const originalPath = `/api/library/components/${stage.definition_id}`;
      const [working, original] = await Promise.all([read(page, base), read(page, originalPath)]);
      expect(working.definition_ref).toEqual(original.item.definition_ref);
      await page.getByRole("button", { name: "Edit definition", exact: true }).click();
      if (stage.lookback_sessions !== undefined && stage.sizing === undefined) {
        await page.getByLabel("Return lookback (sessions)", { exact: true }).fill(String(stage.lookback_sessions));
      } else if (stage.lookback_sessions === undefined && stage.sizing) {
        await page.getByLabel("Sizing", { exact: true }).selectOption(stage.sizing);
      } else {
        throw new Error("Select one reviewed semantic change");
      }
      await page.getByLabel("Reason for this revision", { exact: true }).fill(stage.text);
      const submitted = page.waitForResponse(response => response.request().method() === "POST"
        && response.url().endsWith("/revisions"));
      await page.getByRole("button", { name: "Save new version", exact: true }).click();
      const response = await submitted;
      expect(response.ok()).toBeTruthy();
      const revised = await response.json();
      expect(revised.working.revision).toBe(working.revision + 1);
      expect(revised.working.definition_ref).not.toEqual(working.definition_ref);
      expect(revised.working.meaning_receipt_id).toBeNull();
      expect(revised.working.authorization_receipt_id).toBeNull();
      expect(revised.working.adoption_receipt_id).toBeNull();
      const successor = revised.working.definition_ref.uri.split("/").at(-1);
      await expect.poll(() => new URL(page.url()).searchParams.get("definition_id")).toBe(successor);
      await page.reload();
      expect((await read(page, base)).definition_ref).toEqual(revised.working.definition_ref);
      const historical = await read(page, originalPath);
      expect(historical.definition).toEqual(original.definition);
      expect(historical.item.definition_ref).toEqual(original.item.definition_ref);
      expect(historical.item.formal_report_ref).toEqual(original.item.formal_report_ref);
      evidence.receipt = revised.receipt;
      evidence.predecessor = working.definition_ref;
      evidence.successor = revised.working.definition_ref;
    } else if (stage.action.startsWith("queue_")) {
      if (!stage.text || !stage.text.trim()) throw new Error("Supply the reviewed human message");
      if (stage.action === "queue_answer") await page.getByRole("button", { name: "Answer question", exact: true }).click();
      if (stage.action === "queue_execute") await page.getByLabel("Intent", { exact: true }).selectOption("execute");
      const field = page.getByRole("textbox", { name: stage.action === "queue_answer" ? "Your answer" : "Message", exact: true });
      await field.fill(stage.text);
      const queued = page.waitForResponse(conversationPost);
      await field.press("Control+Enter");
      const response = await queued;
      expect(response.ok()).toBeTruthy();
      const body = await response.json();
      expect(["ready", "queued"]).toContain(body.receipt.disposition);
      expect(body.conversation.conversation_id).toMatch(/^conversation_/);
      if (stage.conversation_id) expect(body.conversation.conversation_id).toBe(stage.conversation_id);
      await expect(page.getByRole("textbox", { name: "Message", exact: true })).toBeFocused();
      evidence.conversation_id = body.conversation.conversation_id;
      evidence.turn_id = body.receipt.turn_id;
      evidence.receipt = body.receipt;
    } else {
      if (!stage.definition_id || !stage.working_id || !stage.text?.trim()) throw new Error("Supply exact reviewed definition and human decision");
      const base = `/api/research/components/${stage.working_id}`;
      const before = await page.request.get(base);
      expect(before.ok()).toBeTruthy();
      const working = await before.json();
      expect(working.definition_ref.uri.split("/").at(-1)).toBe(stage.definition_id);
      if (stage.action === "accept_meaning") {
        expect(working.meaning_receipt_id).toBeNull();
        await page.getByText("Inspect checks and reference cases", { exact: true }).click();
        await expect(page.getByRole("table", { name: "Reference cases" })).toBeVisible();
      } else if (stage.action === "authorize_work") {
        expect(working.meaning_receipt_id).toBeTruthy();
        expect(working.authorization_receipt_id).toBeNull();
        if (!stage.attempts || !stage.seconds) throw new Error("Supply explicit bounded work authority");
        await page.getByLabel("Maximum attempts").fill(String(stage.attempts));
        await page.getByLabel("Seconds per attempt").fill(String(stage.seconds));
      } else {
        expect(working.adoption_receipt_id).toBeNull();
        await page.getByText("Inspect checks and reference cases", { exact: true }).click();
        await page.getByRole("button", { name: "Actual outputs", exact: true }).click();
        await expect(page.getByRole("table", { name: "Actual check outputs" })).toBeVisible();
      }
      await page.getByLabel("Decision note", { exact: true }).fill(stage.text);
      const buttons = { accept_meaning: "Accept meaning", authorize_work: "Authorize checks",
        reject: "Reject implementation", adopt: "Adopt checked version" } as const;
      const action = stage.action as keyof typeof buttons;
      const acknowledged = page.waitForResponse(response => response.request().method() === "POST"
        && response.url().endsWith("/decisions") && response.request().postDataJSON().action === action);
      await page.getByRole("button", { name: buttons[action], exact: true }).click();
      const saved = await acknowledged;
      expect(saved.ok()).toBeTruthy();
      const receipt = (await saved.json()).receipt;
      expect(receipt.command.action).toBe(action);
      expect(receipt.command.definition_ref).toEqual(working.definition_ref);
      await page.reload();
      const after = await page.request.get(base);
      expect(after.ok()).toBeTruthy();
      const retained = await after.json();
      expect(retained.revision).toBe(working.revision + 1);
      expect(retained.definition_ref).toEqual(working.definition_ref);
      expect(retained.adoption_receipt_id).toBe(action === "adopt" ? receipt.receipt_id : null);
      evidence.receipt = receipt;
    }
    await page.screenshot({ path: join(runtime!, `${stage.label}.png`), fullPage: true });
    expect(consoleMessages.pageerror ?? 0).toBe(0);
    evidence.status = "retained_for_review";
  } finally {
    evidence.console_messages = consoleMessages;
    evidence.failed_api_requests = failedRequests;
    writeFileSync(reportPath, JSON.stringify(evidence, null, 2) + "\n", { flag: "wx" });
  }
});
