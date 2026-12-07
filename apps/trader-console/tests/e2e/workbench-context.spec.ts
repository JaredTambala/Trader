/**
 * Browser contract for the shell's canonical URLs, history and responsive navigation.
 * Unauthenticated authoring routes resolve no private object and perform no commands.
 * Authenticated scoped detail and durable commands have separate real API qualification.
 */
import { mkdir } from "node:fs/promises";
import path from "node:path";
import { expect, test } from "@playwright/test";

test.beforeEach(() => {
  test.skip(process.env.CONSOLE_UI_TESTS !== "1", "Opt in to isolated shell qualification.");
});

test("direct links, refresh and history retain the same investigation and exact definition", async ({ page }) => {
  const errors: string[] = [];
  const apiRequests: { url: string; method: string }[] = [];
  page.on("pageerror", error => errors.push(error.message));
  page.on("request", request => { if (new URL(request.url()).pathname.startsWith("/api/")) apiRequests.push({ url: request.url(), method: request.method() }); });
  const query = "?conversation_id=conversation-ui&definition_id=component_1111111111111111";
  await page.goto(`/signals${query}`);
  const nav = page.getByRole("navigation", { name: "Primary" });
  await expect(nav.getByRole("link", { name: "Signal research" })).toHaveAttribute("aria-current", "page");
  await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();
  await expect(page.getByText("Details not loaded", { exact: true })).toHaveCount(0);
  await expect(page.getByLabel("Message")).toHaveCount(0);
  await nav.getByRole("link", { name: "Capital allocation" }).click();
  await expect(page).toHaveURL(`/allocation${query}`);
  await expect(nav.getByRole("link", { name: "Capital allocation" })).toHaveAttribute("aria-current", "page");
  await nav.getByRole("link", { name: "Library" }).click();
  await expect(page).toHaveURL(`/library${query}`);
  await page.goBack();
  await expect(page).toHaveURL(`/allocation${query}`);
  await page.goForward();
  await expect(page).toHaveURL(`/library${query}`);
  await page.reload();
  await expect(nav.getByRole("link", { name: "Signal research" })).toHaveAttribute("href", `/signals${query}`);
  await page.getByText("Inspect exact identity", { exact: true }).click();
  await expect(page.getByText("component_1111111111111111", { exact: true })).toBeVisible();
  expect(apiRequests.length).toBeGreaterThan(0);
  expect(apiRequests.every(request => request.method === "GET")).toBe(true);
  expect(errors).toEqual([]);
});

test("same-route version changes update navigation and bounded context stays reachable on mobile", async ({ page }) => {
  const artifactDir = process.env.CONSOLE_UI_ARTIFACTS ?? "test-results/workbench";
  await mkdir(artifactDir, { recursive: true });
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/signals?conversation_id=conversation-ui&definition_id=component_1111111111111111");
  await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();
  await page.evaluate(() => history.pushState(null, "", "?conversation_id=conversation-ui&definition_id=component_2222222222222222"));
  const allocation = page.getByRole("navigation", { name: "Primary" }).getByRole("link", { name: "Capital allocation" });
  await expect(allocation).toHaveAttribute("href", "/allocation?conversation_id=conversation-ui&definition_id=component_2222222222222222");
  await page.evaluate(() => history.replaceState(null, "", "?conversation_id=conversation-ui&definition_id=component_3333333333333333"));
  await expect(allocation).toHaveAttribute("href", "/allocation?conversation_id=conversation-ui&definition_id=component_3333333333333333");
  await page.goBack();
  await expect(allocation).toHaveAttribute("href", "/allocation?conversation_id=conversation-ui&definition_id=component_1111111111111111");
  await page.goForward();
  await expect(allocation).toHaveAttribute("href", "/allocation?conversation_id=conversation-ui&definition_id=component_3333333333333333");
  await page.screenshot({ path: path.join(artifactDir, "shell-desktop.png") });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.keyboard.press("Tab");
  const skip = page.getByRole("link", { name: "Skip to workspace" });
  await skip.focus();
  await page.keyboard.press("Enter");
  await expect(page.locator("#workspace-content")).toBeFocused();
  const library = page.getByRole("navigation", { name: "Primary" }).getByRole("link", { name: "Library" });
  await library.focus();
  await expect(library).toBeFocused();
  expect(await library.evaluate(element => getComputedStyle(element).outlineStyle)).not.toBe("none");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Library" })).toBeVisible();
  await page.getByText("Inspect exact identity", { exact: true }).click();
  await page.getByRole("button", { name: "Copy", exact: true }).first().click();
  await expect(page.getByRole("button", { name: "Copied", exact: true }).or(page.getByText(/Could not copy/))).toBeVisible();
  await page.getByText("Inspect exact identity", { exact: true }).click();
  await page.getByText("Inspect exact identity", { exact: true }).click();
  await expect(page.getByText("component_3333333333333333", { exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  expect(await page.evaluate(() => document.documentElement.scrollHeight <= innerHeight)).toBe(true);
  await page.screenshot({ path: path.join(artifactDir, "shell-mobile.png") });
});

test("cancelling a sign-in keeps the exact research link and allows another attempt", async ({ page }) => {
  const address = "/signals?conversation_id=conversation-ui&definition_id=component_1111111111111111&view=code";
  // Supply the browser's final response after a cancelled challenge.
  await page.route("**/api/authentication?sign_in=true", route => route.fulfill({
    status: 401, headers: { "www-authenticate": 'Basic realm="Trader"' },
  }));
  await page.goto(address);
  const signIn = page.getByRole("button", { name: "Sign in", exact: true });
  await signIn.click();
  await expect(page.getByRole("alert").filter({ hasText: "Sign-in was not completed" })).toBeVisible();
  await expect(signIn).toBeEnabled();
  await expect(page).toHaveURL(address);
  await expect(page.getByLabel("Public conversation turns")).toHaveCount(0);
});
