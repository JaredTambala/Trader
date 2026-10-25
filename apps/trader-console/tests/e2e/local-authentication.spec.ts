import { expect, test } from "@playwright/test";

test.use({ trace: "off" });

const username = process.env.CONSOLE_AUTH_USERNAME;
const password = process.env.CONSOLE_AUTH_PASSWORD;
const principal = process.env.CONSOLE_AUTH_PRINCIPAL;
const scope = process.env.CONSOLE_AUTH_SCOPE;

test("local native authentication challenge retains exact human across same-origin reads", async ({ page, context }) => {
  test.skip(!username || !password || !principal || !scope, "Requires explicitly configured local authentication deployment");
  await page.goto("/");
  await expect(page.getByRole("link", { name: "Sign in", exact: true })).toBeVisible();
  expect((await page.request.get("/api/hypothesis-briefs")).status()).toBe(401);

  // Handle Chromium's native HTTP auth challenge, without preattaching a header
  // or configuring context httpCredentials. Disable interception after sign-in
  // to prove subsequent browser requests use its actual authentication cache.
  const session = await context.newCDPSession(page);
  let challenges = 0;
  await session.send("Fetch.enable", { handleAuthRequests: true });
  const pending: Promise<unknown>[] = [];
  const continueRequest = (event: { requestId: string }) => {
    pending.push(session.send("Fetch.continueRequest", { requestId: event.requestId }));
  };
  session.on("Fetch.requestPaused", continueRequest);
  session.on("Fetch.authRequired", async (event) => {
    challenges += 1;
    expect(event.authChallenge.scheme).toBe("basic");
    expect(event.authChallenge.realm).toBe("Trader Console");
    await session.send("Fetch.continueWithAuth", {
      requestId: event.requestId,
      authChallengeResponse: { response: "ProvideCredentials", username, password },
    });
  });
  await page.getByRole("link", { name: "Sign in", exact: true }).click();
  await expect(page.getByText(`Signed in as ${principal} · ${scope}`, { exact: true })).toBeVisible();
  expect(challenges).toBe(1);
  session.off("Fetch.requestPaused", continueRequest);
  await Promise.all(pending);
  await session.send("Fetch.disable");
  await session.detach();

  const ownerRead = await page.evaluate(async () => {
    const response = await fetch("/api/hypothesis-briefs");
    return { status: response.status, body: await response.json() };
  });
  if (ownerRead.status === 503) {
    expect(ownerRead.body.code).toBe("hypothesis_brief_storage_unavailable");
    expect(ownerRead.body.message).toBe("Install Console hypothesis brief bindings explicitly");
  } else {
    expect(ownerRead.status).toBe(200);
    expect(ownerRead.body.items).toEqual([]);
  }
  const authenticated = await page.evaluate(async () => {
    const response = await fetch("/api/authentication");
    return { status: response.status, body: await response.json() };
  });
  expect(authenticated).toEqual({ status: 200, body: { authenticated: true, principal_id: principal, scope_id: scope } });
  await page.reload();
  await expect(page.getByText(`Signed in as ${principal} · ${scope}`, { exact: true })).toBeVisible();
  await page.goto("/research");
  await expect(page.getByRole("heading", { name: "Your hypotheses" })).toBeVisible();
});
