/**
 * Signed-in Console journey against the private attachment API and its indexer.
 * Chromium prints synthetic text and scanned PDFs. A fresh browser context
 * reopens the persisted editions through the same public routes as the first.
 */
import { createHash, randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, test, type Page } from "@playwright/test";

const runtime = process.env.CONSOLE_SOURCE_ATTACHMENT_RUNTIME;
function readCredentials(directory: string) {
  return JSON.parse(readFileSync(join(directory, "browser-auth.private.json"), "utf8")) as { username: string; password: string };
}
const credentials = runtime ? readCredentials(runtime) : undefined;
test.use({ httpCredentials: credentials, trace: "off" });

async function makePdf(page: Page, text: string, scanned = false, mixed = false) {
  const sheet = await page.context().newPage();
  try {
    if (scanned) {
      await sheet.setContent('<canvas width="600" height="200"></canvas>');
      await sheet.locator("canvas").evaluate((canvas: HTMLCanvasElement, value) => {
        const pen = canvas.getContext("2d")!;
        pen.font = "24px sans-serif";
        pen.fillText(value, 10, 80);
      }, text);
    } else {
      await sheet.setContent("<p></p>");
      await sheet.locator("p").evaluate((paragraph, value) => { paragraph.textContent = value; }, text);
    }
    if (mixed) {
      await sheet.locator("body").evaluate(body => {
        const canvas = document.createElement("canvas");
        canvas.style.cssText = "display:block;break-before:page";
        canvas.getContext("2d")!.fillText("Only visible on the original second page", 10, 30);
        body.append(canvas);
      });
    }
    const buffer = await sheet.pdf();
    return { file: { name: "source.pdf", mimeType: "application/pdf", buffer }, sha: createHash("sha256").update(buffer).digest("hex") };
  } finally { await sheet.close(); }
}

async function openSources(page: Page) {
  await page.goto("/api/authentication?sign_in=true");
  await page.goto("/signals");
  const trigger = page.getByRole("button", { name: "Source attachments" });
  await trigger.focus();
  await trigger.press("Enter");
  return page.getByRole("dialog", { name: "Source attachments" });
}

test("a researcher indexes, reopens, replaces and retries their own PDFs across signed-in sessions", async ({ browser, page, baseURL }) => {
  test.skip(!runtime, "Requires the disposable signed-in source attachment runtime.");
  test.setTimeout(120_000);
  const title = `Source trial ${randomUUID()}`;
  const first = await makePdf(page, "Rank sectors by their trailing month return.", false, true);
  const revised = await makePdf(page, "Rank sectors by trailing returns and rebalance each Friday.");
  const scan = await makePdf(page, "Scanned equation", true);
  const sources = await openSources(page);
  await sources.getByRole("button", { name: "Attach a PDF" }).click();
  await sources.getByLabel("PDF file").setInputFiles(first.file);
  await sources.getByLabel("Source title").fill(title);
  const confirmed = page.waitForResponse(response => response.request().method() === "POST" && new URL(response.url()).pathname === "/api/research/source-attachments");
  await sources.getByRole("button", { name: "Upload PDF" }).click();
  const accepted = await confirmed;
  expect(accepted.status()).toBe(202);
  const { attachment_id } = await accepted.json() as { attachment_id: string };
  await expect(sources.getByText("Indexed", { exact: true })).toBeVisible({ timeout: 25_000 });
  await expect(sources.getByText(first.sha)).toBeVisible();
  await expect(sources.getByText("PDF pages with no extractable text: 2.")).toBeVisible();
  await sources.getByRole("button", { name: "Open original PDF" }).click();
  await expect(sources.getByRole("spinbutton", { name: "Page" })).toHaveValue("2");
  await expect(sources.getByText("Open original PDF", { exact: true })).toBeHidden();
  await expect(sources.getByRole("region", { name: "PDF document" }).locator('[data-page-number="2"] canvas')).toBeVisible();
  const returnButton = sources.getByRole("button", { name: "Back to sources" });
  await returnButton.focus();
  await returnButton.press("Enter");
  await expect(sources.getByRole("button", { name: "Open original PDF" })).toBeFocused();
  const oldSource = await sources.locator("dd").last().innerText();
  await expect(sources.getByText("Indexed source ID")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("button", { name: "Source attachments" })).toBeFocused();

  const otherRuntime = process.env.CONSOLE_SOURCE_ATTACHMENT_OTHER_RUNTIME;
  const otherOrigin = process.env.CONSOLE_SOURCE_ATTACHMENT_OTHER_ORIGIN;
  if (otherRuntime && otherOrigin) {
    const outsider = await browser.newContext({ baseURL: otherOrigin, httpCredentials: readCredentials(otherRuntime) });
    try {
      const foreign = await openSources(await outsider.newPage());
      await foreign.getByLabel("Search by title").fill(title);
      await foreign.getByRole("button", { name: "Search sources" }).click();
      await expect(foreign.getByText("No sources match this title.")).toBeVisible();
      const hidden = await outsider.request.get(`/api/research/source-attachments/${encodeURIComponent(attachment_id)}`);
      expect(hidden.status()).toBe(404);
      expect(await hidden.text()).not.toContain(first.sha);
    } finally { await outsider.close(); }
  }

  const fresh = await browser.newContext({ baseURL, httpCredentials: credentials });
  try {
    const library = await fresh.newPage();
    await library.goto("/api/authentication?sign_in=true");
    await library.goto("/library");
    await library.getByRole("button", { name: "Add document" }).click();
    const later = library.getByRole("dialog", { name: "Library sources" });
    await expect(later.getByText(/private Library/)).toBeVisible();
    await expect(later.getByText(/Storage and embedding settings configured/)).toBeVisible();
    await later.getByLabel("PDF file").setInputFiles(first.file);
    await later.getByRole("button", { name: "Upload PDF" }).click();
    await expect(later.getByText(attachment_id, { exact: true })).toBeVisible();
    await library.keyboard.press("Escape");
    await library.getByRole("button", { name: "Library sources" }).click();
    await later.getByLabel("Search by title").fill(title);
    await later.getByRole("button", { name: "Search sources" }).click();
    await later.getByRole("button", { name: title, exact: true }).click();
    await expect(later.getByText(oldSource, { exact: true })).toBeVisible();
    await later.getByRole("button", { name: "Replace edition" }).click();
    await later.getByLabel("PDF file").setInputFiles(revised.file);
    await later.getByRole("button", { name: "Submit replacement" }).click();
    await expect(later.getByText("Indexed", { exact: true })).toBeVisible({ timeout: 25_000 });
    await expect(later.getByText(revised.sha)).toBeVisible();
    await later.getByRole("button", { name: "Back to saved sources" }).click();
    const previous = later.getByRole("listitem").filter({ hasText: "Previous edition" });
    await previous.getByRole("button", { name: title, exact: true }).click();
    await expect(later.getByText(first.sha)).toBeVisible();
    await expect(later.getByText(oldSource, { exact: true })).toBeVisible();
    await expect(later.getByRole("button", { name: "Replace edition" })).toHaveCount(0);
    await later.getByRole("button", { name: "Back to saved sources" }).click();
    await later.getByRole("button", { name: "Attach a PDF" }).click();
    await later.getByLabel("PDF file").setInputFiles(scan.file);
    await later.getByLabel("Source title").fill(`${title} scan`);
    await later.getByRole("button", { name: "Upload PDF" }).click();
    await expect(later.getByText("Indexing failed", { exact: true })).toBeVisible({ timeout: 25_000 });
    await expect(later.getByText(scan.sha)).toBeVisible();
    const retryResponse = later.page().waitForResponse(response => response.request().method() === "POST" && response.url().endsWith("/retry"));
    await later.getByRole("button", { name: "Retry indexing" }).click();
    expect((await retryResponse).status()).toBe(202);
    await expect(later.getByRole("button", { name: "Retry indexing" })).toBeEnabled({ timeout: 25_000 });
    await expect(later.getByText(scan.sha)).toBeVisible();
  } finally { await fresh.close(); }
});

test("a question keeps its saved PDF through retry, cited answers and a fresh conversation", async ({ page, browser, baseURL }) => {
  test.skip(!runtime || !process.env.CONSOLE_DOCUMENT_QUESTION_FIXTURE,
    "Requires an isolated signed-in Console, recoverable indexing outage and controlled Methods worker.");
  test.setTimeout(180_000);
  const title = "Momentum study " + randomUUID();
  const first = await makePdf(page, "The author measures momentum using the previous twelve months.");
  const question = "How does the author measure momentum?";
  await page.goto("/api/authentication?sign_in=true");
  await page.goto("/signals");
  const draft = page.getByLabel("Message", { exact: true });
  const send = page.getByRole("button", { name: "Send", exact: true });
  await draft.fill(question);
  const add = page.getByRole("button", { name: "Add document" });
  await add.focus();
  await page.keyboard.press("Enter");
  const dialog = page.getByRole("dialog", { name: "Source attachments" });
  await dialog.getByLabel("PDF file").setInputFiles(first.file);
  await dialog.getByLabel("Source title").fill(title);
  await dialog.getByRole("button", { name: "Upload PDF" }).click();
  const selected = page.getByRole("list", { name: "Selected documents" });
  await expect(selected).toContainText(title);
  await expect(draft).toHaveValue(question);
  await expect(send).toBeDisabled();
  await selected.getByRole("button", { name: "Retry indexing" }).click({ timeout: 30000 });
  await expect(selected).toContainText("Indexed", { timeout: 30000 });
  await expect(draft).toHaveValue(question);
  await expect(page.getByLabel("Intent")).toHaveValue("explore");
  const list = await page.request.get("/api/research/source-attachments", { params: { q: title } });
  const { items } = await list.json();
  expect(items).toHaveLength(1);
  const pin = { source_id: items[0].source_id, content_sha256: first.sha };
  async function ask(view: Page, text: string) {
    const response = view.waitForResponse(r => r.request().method() === "POST" && /\/conversations(?:\/[^/]+\/turns)?$/.test(r.url()));
    await view.getByRole("button", { name: "Send", exact: true }).click();
    const saved = await response;
    expect(saved.ok()).toBeTruthy();
    expect(saved.request().postDataJSON()).toMatchObject({ text, intent: "explore", context: { document_editions: [pin] } });
    return (await saved.json()).conversation.conversation_id;
  }
  async function read(view: Page, note: string) {
    const message = view.getByLabel("Message", { exact: true });
    await expect(view.getByRole("list", { name: "Selected documents" })).toContainText(title);
    await message.fill(note);
    const link = view.getByRole("button", { name: title + " · PDF page 1" }).last();
    await link.click({ timeout: 45000 });
    const reader = view.getByRole("dialog", { name: "Cited document" });
    await expect(reader.locator('[data-page-number="1"] canvas')).toBeVisible();
    await view.keyboard.press("Escape");
    await expect(reader).toBeHidden();
    await expect(message).toHaveValue(note);
  }
  const id = await ask(page, question);
  const follow = "What lookback does that imply?";
  await expect(page.getByText("The author uses twelve months.", { exact: true }).first()).toBeVisible({ timeout: 45000 });
  await read(page, follow);
  expect(await ask(page, follow)).toBe(id);
  await expect(page.getByText("The lookback is twelve months.", { exact: true }).first()).toBeVisible({ timeout: 45000 });
  await read(page, "Keep this draft.");
  const fresh = await browser.newContext({ baseURL, httpCredentials: credentials });
  try {
    const view = await fresh.newPage();
    await view.goto("/api/authentication?sign_in=true");
    await view.goto("/library");
    await view.getByRole("button", { name: "Library sources" }).click();
    await view.getByRole("button", { name: title, exact: true }).click();
    await view.getByRole("link", { name: "Ask about this document" }).click();
    await expect(view.getByRole("list", { name: "Selected documents" })).toContainText(title);
    await view.getByLabel("Message", { exact: true }).fill(question);
    expect(await ask(view, question)).not.toBe(id);
    await read(view, "A new investigation.");
    const again = await view.request.get("/api/research/source-attachments", { params: { q: title } });
    expect((await again.json()).items).toMatchObject([{ ...pin, attachment_id: items[0].attachment_id }]);
  } finally { await fresh.close(); }
});
