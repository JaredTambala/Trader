// Run from the built Console directory. The private synthetic credential arrives on stdin.
const { readFileSync } = require("node:fs");
const { createRequire } = require("node:module");
const path = require("node:path");
const assert = require("node:assert/strict");
const { chromium } = createRequire(path.join(process.cwd(), "package.json"))("playwright");

async function main() {
  const fixture = JSON.parse(readFileSync(0, "utf8"));
  const browser = await chromium.launch();
  const headers = { "Cache-Control": "no-store" };
  const definitionPath = "/api/library/components/" + fixture.definitionId;
  const conversationPath = "/api/research/conversations/" + fixture.conversationId;
  try {
    const anonymous = await browser.newContext();
    const denied = await anonymous.request.get(fixture.origin + conversationPath, { headers });
    assert.equal(denied.status(), 401);
    await anonymous.close();

    const signedIn = await browser.newContext({
      httpCredentials: { username: fixture.username, password: fixture.password },
    });
    const page = await signedIn.newPage();
    await page.goto(fixture.origin + "/api/authentication?sign_in=true");
    const identity = await page.evaluate(async () => (await fetch("/api/authentication")).json());
    assert.equal(identity.authenticated, true);
    assert.equal(identity.principal_id, fixture.owner);
    assert.equal(identity.scope_id, fixture.scope);
    await page.goto(fixture.origin + "/signals?conversation_id=" + fixture.conversationId);
    const turns = page.locator('[aria-label="Public conversation turns"] article');
    await turns.last().waitFor();
    assert.equal(await turns.count(), fixture.turnCount);

    const latest = await page.evaluate(async (url) => {
      const response = await fetch(url);
      return { status: response.status, body: await response.json() };
    }, definitionPath);
    assert.equal(latest.status, 200, JSON.stringify(latest.body));
    const detail = latest.body;
    assert.equal(detail.item.formal_report_ref.uri, fixture.later.uri);
    assert.equal(detail.item.formal_report_ref.metadata.payload_sha256, fixture.later.metadata.payload_sha256);
    const release = await page.evaluate(async (url) => (await fetch(url)).json(), conversationPath);
    assert.equal(release.active_attempt, null);

    const action = turns.last().locator("summary").filter({ hasText: /^View formal report$/ });
    const returned = page.waitForResponse(reply => reply.url().includes("/api/library/components/formal-reports/"));
    await action.click({ timeout: 10000 });
    const response = await returned;
    assert.equal(response.status(), 200);
    const formal = await response.json();
    assert.equal(formal.artifact_ref.uri, fixture.original.uri);
    assert.equal(formal.artifact_ref.metadata.payload_sha256, fixture.original.metadata.payload_sha256);
    assert.ok(formal.metadata.blockers.includes(fixture.originalBlocker));
    assert.ok(!formal.metadata.blockers.includes(fixture.laterBlocker));
    const report = action.locator("xpath=..");
    await report.getByText(fixture.originalBlocker, { exact: true }).waitFor();
    await report.getByText("Inspect exact identity", { exact: true }).click();
    await report.getByText(fixture.original.metadata.payload_sha256, { exact: true }).waitFor();
    if (process.env.TRADER_DEV_OUTPUT_DIR) {
      await page.screenshot({ path: path.join(process.env.TRADER_DEV_OUTPUT_DIR, "stopped-methods-original-report.png") });
    }
    if (fixture.revise) {
      const methods = turns.nth(1);
      await methods.getByText("View formal report", { exact: true }).click();
      await methods.getByRole("button", { name: "Revise from this report" }).click({ timeout: 6000 });
      await page.getByLabel("Revision instructions").fill("Please clarify the history needed to fix this finding.");
      const posted = page.waitForResponse(reply => reply.request().method() === "POST"
        && reply.url().endsWith(conversationPath + "/turns"), { timeout: 8000 });
      await page.getByRole("button", { name: "Send revision request" }).click();
      const saved = await posted;
      assert.ok(saved.ok(), await saved.text());
      const command = saved.request().postDataJSON();
      assert.equal(command.intent, "revise");
      assert.equal(command.context.result_turn_id, fixture.resultId);
      assert.equal(command.context.selected_ref.uri, formal.definition_ref.uri);
      assert.deepEqual(command.context.evidence_refs.map(item => item.metadata.payload_sha256),
        [fixture.original.metadata.payload_sha256]);
    }
  } finally {
    await browser.close();
  }
}
main().catch(error => { console.error(error); process.exitCode = 1; });
