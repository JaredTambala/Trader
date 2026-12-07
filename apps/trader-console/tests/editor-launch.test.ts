import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { GET, POST } from "../src/app/api/investigation-editor/route";
import { editorDestination, LaunchTickets, nativeSession } from "../src/server/editor-launch";

vi.mock("../src/server/editor-launch", async importActual => ({
  ...await importActual<typeof import("../src/server/editor-launch")>(),
  nativeSession: vi.fn(async () => "code-server-session=fixture"),
}));

const web = "http://127.0.0.1:18950";
const host = "127.0.0.1:18950";
const slot = "ide-18954.localhost";
const target = { port: 18954, socket: "/local/socket", passwordFile: "/local/private" };
const owned = { conversation_id: "pilot", editor_port: target.port };
const auth = { authorization: "Basic Zml4dHVyZQ==" };
const read = (headers: Record<string, string> = auth, site = "same-origin", authority = host) =>
  GET(new Request(web + "/api/investigation-editor?conversation=pilot&folder=/workspace/draft&file=definition.py&port=19000", {
    headers: { host: authority, "sec-fetch-site": site, ...headers },
  }));
const exchange = (ticket: string, hostname = slot, origin = web) => {
  const body = "ticket=" + ticket;
  return POST(new Request("http://" + hostname + ":18950/api/investigation-editor", {
    method: "POST", body, headers: { host: hostname + ":18950", origin,
      "content-type": "application/x-www-form-urlencoded", "content-length": String(body.length) },
  }));
};
beforeEach(() => {
  vi.stubEnv("TRADER_EDITOR_CONSOLE_ORIGIN", web);
  vi.stubEnv("TRADER_CONSOLE_API_ORIGIN", "http://localhost:8001");
  vi.stubEnv("TRADER_EDITOR_TARGETS", JSON.stringify({ "18954": target }));
  vi.stubGlobal("fetch", vi.fn(async () => Response.json(owned)));
});
afterEach(() => { vi.unstubAllEnvs(); vi.unstubAllGlobals(); vi.clearAllMocks(); });

describe("opening an investigation editor", () => {
  it("requires a local signed-in Console before looking up the investigation", async () => {
    expect((await read({})).status).toBe(401);
    expect((await read(auth, "cross-site")).status).toBe(403);
    expect((await read(auth, "same-origin", "localhost:19000")).status).toBe(403);
    expect(fetch).not.toHaveBeenCalled();
  });
  it("fails closed when the API denies the lookup or supplies no matching editor binding", async () => {
    for (const status of [401, 403, 404]) {
      vi.mocked(fetch).mockResolvedValueOnce(new Response(null, { status }));
      expect((await read()).status).toBe(status === 401 ? 401 : 403);
    }
    for (const invalid of [{ ...owned, conversation_id: "other" }, { ...owned, editor_port: null }]) {
      vi.mocked(fetch).mockResolvedValueOnce(Response.json(invalid));
      expect((await read()).status).toBe(409);
    }
    expect(nativeSession).not.toHaveBeenCalled();
  });
  it.each([429, 503])("offers a retry when the investigation lookup returns %i", async status => {
    vi.mocked(fetch).mockResolvedValueOnce(new Response(null, { status }));
    const response = await read();
    expect(response.status).toBe(503);
    expect(await response.text()).toContain("Reload the editor");
    expect(nativeSession).not.toHaveBeenCalled();
  });
  it("opens only the assigned editor and file and accepts the launch only once", async () => {
    const result = await read();
    expect(result.status).toBe(200);
    expect(String(vi.mocked(fetch).mock.calls[0]?.[0])).toBe("http://localhost:8001/api/research/conversations/pilot");
    expect(vi.mocked(fetch).mock.calls[0]?.[1]).toMatchObject({ headers: auth, redirect: "error" });
    const html = await result.text();
    const ticket = html.match(/name="ticket" value="([a-f0-9]{64})"/)?.[1];
    expect(ticket).toBeTruthy();
    expect(html).not.toContain("code-server-session");
    expect((await exchange(ticket!, "ide-19000.localhost")).status).toBe(403);
    expect((await exchange(ticket!, slot, "http://localhost:19000")).status).toBe(403);
    expect(nativeSession).not.toHaveBeenCalled();
    const opened = await exchange(ticket!);
    expect(opened.status).toBe(303);
    expect(nativeSession).toHaveBeenCalledWith(target);
    const destination = new URL(opened.headers.get("location")!);
    expect(destination.host).toBe(slot + ":18954");
    expect(destination.searchParams.get("folder")).toBe("/workspace/draft");
    expect(JSON.parse(destination.searchParams.get("payload")!)).toEqual([
      ["openFile", "vscode-remote://ide-18954.localhost:18954/workspace/draft/definition.py"],
    ]);
    expect(destination.href).not.toContain(ticket);
    expect(opened.headers.get("set-cookie")).toBe("code-server-session=fixture; Path=/; Max-Age=3600; HttpOnly; Secure; SameSite=None; Partitioned");
    expect((await exchange(ticket!)).status).toBe(403);
    expect(nativeSession).toHaveBeenCalledTimes(1);
  });
  it("expires an unredeemed launch at thirty seconds", () => {
    const cache = new LaunchTickets();
    const id = cache.issue(target, "/workspace", 100);
    expect(cache.redeem(id, slot, 30_100)).toBeUndefined();
  });
  it("requires an investigation folder and a relative Python file", () => {
    expect(editorDestination(18954, "/tmp", "definition.py")).toBeUndefined();
    expect(editorDestination(18954, "/workspace", "/private/file.py")).toBeUndefined();
    expect(editorDestination(18954, "/workspace", null)).toContain("folder=%2Fworkspace");
  });
});
