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
    const later = await openSources(await fresh.newPage());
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
