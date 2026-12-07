import { LaunchTickets, editorDestination, editorHostname, nativeSession, targetForPort } from "../../../server/editor-launch";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
const tickets = new LaunchTickets();
const headers = { "Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff" };
const fail = (message: string, status: number) => new Response(message, { status, headers });
function localOrigin(raw: string | undefined) {
  const url = new URL(raw ?? "about:blank");
  if (url.protocol !== "http:" || !["localhost", "127.0.0.1"].includes(url.hostname)
      || raw !== url.origin || !url.port) throw new Error("Missing local Console configuration");
  return url;
}

/** Resolve the signed-in owner's investigation before minting a short-lived editor launch. */
export async function GET(request: Request) {
  try {
    const web = localOrigin(process.env.TRADER_EDITOR_CONSOLE_ORIGIN);
    const api = localOrigin(process.env.TRADER_CONSOLE_API_ORIGIN);
    const site = request.headers.get("sec-fetch-site");
    if (request.headers.get("host") !== web.host || (site !== "same-origin" && site !== "none"))
      return fail("Open Code workspace from the local Console.", 403);
    const auth = request.headers.get("authorization");
    if (!auth) return fail("Sign in to the Console, then reopen Code workspace.", 401);
    const params = new URL(request.url).searchParams;
    const id = params.get("conversation");
    if (!id || !/^[A-Za-z0-9_-]{1,160}$/.test(id)) return fail("Invalid investigation.", 400);
    const lookup = await fetch(new URL(`/api/research/conversations/${id}`, api), {
      headers: { authorization: auth }, redirect: "error", cache: "no-store", signal: AbortSignal.timeout(8_000),
    });
    if (lookup.status === 401) return fail("Sign in to the Console, then reopen Code workspace.", 401);
    if (lookup.status === 403 || lookup.status === 404) {
      return fail("This investigation is unavailable to the signed-in account.", 403);
    }
    if (!lookup.ok) return fail("The research API is unavailable. Reload the editor to try again.", 503);
    const owned = await lookup.json();
    const target = targetForPort(process.env.TRADER_EDITOR_TARGETS, owned.editor_port);
    if (owned.conversation_id !== id || !target) return fail("No editor is configured for this investigation.", 409);
    const destination = editorDestination(target.port, params.get("folder") ?? "/workspace", params.get("file"));
    if (!destination) return fail("Invalid editor selection.", 400);
    const ticket = tickets.issue(target, destination);
    const receiver = `http://${editorHostname(target.port)}:${web.port}`;
    // The ticket goes in a POST body. It cannot appear in browser history, referral headers or access-log URLs.
    const nonce = crypto.randomUUID();
    return new Response(`<!doctype html><html><head><meta charset=utf-8><title>Opening Code workspace</title></head><body><form method="post" action="${receiver}/api/investigation-editor"><input type="hidden" name="ticket" value="${ticket}"><button>Open Code workspace</button></form><script nonce="${nonce}">document.forms[0].submit()</script></body></html>`, {
      headers: { ...headers, "Referrer-Policy": "strict-origin", "Content-Type": "text/html; charset=utf-8",
        "Content-Security-Policy": `default-src 'none'; script-src 'nonce-${nonce}'; form-action ${receiver} ${new URL(destination).origin}; frame-ancestors 'self'; base-uri 'none'` },
    });
  } catch { return fail("Code workspace is unavailable. Check its local configuration and retry.", 503); }
}

/** Exchange a ticket once on its isolated editor host and navigate to the requested native folder. */
export async function POST(request: Request) {
  try {
    const web = localOrigin(process.env.TRADER_EDITOR_CONSOLE_ORIGIN);
    const authority = request.headers.get("host") ?? "";
    const match = /^(ide-[0-9]{4,5}\.localhost):([0-9]+)$/.exec(authority);
    if (!match || match[2] !== web.port || request.headers.get("origin") !== web.origin)
      return fail("Open this editor from its investigation.", 403);
    if (request.headers.get("content-type") !== "application/x-www-form-urlencoded"
        || !/^\d{1,3}$/.test(request.headers.get("content-length") ?? "")) return fail("Invalid launch.", 400);
    const raw = await request.text();
    const record = /^ticket=[a-f0-9]{64}$/.test(raw) && tickets.redeem(raw.slice(7), match[1]!);
    if (!record) return fail("This editor link expired. Reopen Code workspace.", 403);
    const cookie = await nativeSession(record.target);
    return new Response(null, { status: 303, headers: {
      ...headers, Location: record.destination,
      "Set-Cookie": `${cookie}; Path=/; Max-Age=3600; HttpOnly; Secure; SameSite=None; Partitioned`,
    } });
  } catch { return fail("The local editor could not sign in. Reopen Code workspace to retry.", 503); }
}
