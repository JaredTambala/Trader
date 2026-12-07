import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, beforeEach, expect, it } from "vitest";
import { nativeSession } from "../src/server/editor-launch";

let directory: string;
beforeEach(async () => { directory = await mkdtemp(join(tmpdir(), "trader-editor-")); });
afterEach(async () => { await rm(directory, { recursive: true, force: true }); });

it.each([
  { status: 302, cookie: "code-server-session=test-value; Path=/", accepted: true },
  { status: 302, cookie: undefined, accepted: false },
  { status: 401, cookie: "code-server-session=test-value", accepted: false },
])("checks the native login response (status=$status, cookie=$cookie)", async ({ status, cookie, accepted }) => {
  const socket = join(directory, "editor.sock");
  const passwordFile = join(directory, "credential");
  const password = " editor test & one space ";
  await writeFile(passwordFile, password + "\r\n", { mode: 0o600 });
  const observed: { method?: string; path?: string; form?: string; authorization?: string; cookie?: string } = {};
  const editor = createServer(async (request, response) => {
    observed.method = request.method;
    observed.path = request.url;
    observed.authorization = request.headers.authorization;
    observed.cookie = request.headers.cookie;
    const chunks: Buffer[] = [];
    for await (const chunk of request) chunks.push(chunk);
    observed.form = Buffer.concat(chunks).toString();
    if (cookie) response.setHeader("set-cookie", cookie);
    response.writeHead(status).end();
  });
  await new Promise<void>((resolve, reject) => { editor.once("error", reject).listen(socket, resolve); });
  try {
    const login = nativeSession({ port: 18954, socket, passwordFile });
    if (accepted) await expect(login).resolves.toBe("code-server-session=test-value");
    else await expect(login).rejects.toThrow("did not accept");
    expect(observed).toEqual({ method: "POST", path: "/login", form: new URLSearchParams({ password }).toString(), authorization: undefined, cookie: undefined });
  } finally {
    await new Promise<void>((resolve, reject) => editor.close(error => error ? reject(error) : resolve()));
  }
});
