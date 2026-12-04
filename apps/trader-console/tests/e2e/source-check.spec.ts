import { test, expect } from "@playwright/test";
import path from "node:path";

test("Research review opens two source formats and keeps the selected revision", async ({ page }) => {
  const id = process.env.TRADER_TEST_DEFINITION_ID;
  test.skip(!id, "Run from the scoped Source check browser fixture.");
  const output = process.env.TRADER_DEV_OUTPUT_DIR;
  await page.goto(`/signals?definition_id=${id}`);
  const button = page.getByRole("button", { name: "Source check", exact: true });
  await button.focus();
  await page.keyboard.press("Enter");
  const dialog = page.getByRole("dialog", { name: "Source check" });
  await expect(dialog.getByText("Researcher choice").first()).toBeVisible();
  await expect(dialog.getByText("Trader proposal").first()).toBeVisible();
  await expect(dialog.getByText(/Original unavailable/)).toBeVisible();
  if (output) await page.screenshot({ path: path.join(output, "source-check.png") });
  const pdf = dialog.getByRole("button", { name: /Open Synthetic study, PDF page 2/ });
  await pdf.click();
  const image = dialog.getByRole("img");
  await expect(image).toBeVisible();
  await expect.poll(() => image.evaluate(node => (node as HTMLImageElement).naturalWidth)).toBeGreaterThan(500);
  if (output) await page.screenshot({ path: path.join(output, "pdf-page.png") });
  await dialog.getByRole("button", { name: "Back to sources" }).click();
  await expect(pdf).toBeFocused();
  await dialog.getByRole("button", { name: /Open Ranking note, Word paragraph 2/ }).click();
  await expect(dialog.getByText("Rank sectors by their trailing return.")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(button).toBeFocused();
  expect(new URL(page.url()).searchParams.get("definition_id")).toEqual(id);
  await page.reload();
  await expect(button).toBeVisible();
});

test("a whole book scrolls locally, returns to the citation and rechecks on reopen", async ({ page }) => {
  const id = process.env.TRADER_TEST_BOOK_ID;
  test.skip(!id, "Run from the scoped Source check browser fixture.");
  const reads: string[] = [];
  page.on("request", request => {
    if (request.url().includes("/sources/")) reads.push(request.url().split("/").pop()!);
  });
  await page.goto(`/signals?definition_id=${id}`);
  await page.getByRole("button", { name: "Source check", exact: true }).click();
  const open = page.getByText("Open document", { exact: true });
  await open.click();
  const pages = page.getByRole("region", { name: "PDF document" });
  const cited = pages.locator('[data-page-number="2"] canvas').first();
  await expect(cited).toBeInViewport({ timeout: 15000 });
  await pages.hover();
  await page.mouse.wheel(0, -2000);
  await expect(page.getByLabel("Page", { exact: true })).toHaveValue("1");
  await expect(pages.locator('[data-page-number="1"] canvas').first()).toBeInViewport();
  await page.getByRole("button", { name: "Cited page 2" }).click();
  await expect(cited).toBeInViewport();
  expect(reads).toEqual(["document"]);
  await page.getByRole("button", { name: "Back to sources" }).click();
  await open.click();
  await expect(cited).toBeInViewport();
  expect(reads).toEqual(["document", "document"]);
});
