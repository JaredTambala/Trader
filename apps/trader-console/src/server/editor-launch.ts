/** Local, one-use tickets bridge the Console and one isolated code-server origin. */
import { randomBytes } from "node:crypto";
import { readFile } from "node:fs/promises";
import { request as httpRequest } from "node:http";
import { isAbsolute } from "node:path";

export type Target = { port: number; socket: string; passwordFile: string };
export type Launch = { target: Target; destination: string; until: number };
export class LaunchTickets {
  private readonly records = new Map<string, Launch>();

  issue(target: Target, destination: string, now = Date.now()): string {
    for (const [key, record] of this.records) if (record.until <= now) this.records.delete(key);
    if (this.records.size >= 256) throw new Error("Editor launch capacity reached");
    const key = randomBytes(32).toString("hex");
    this.records.set(key, { target, destination, until: now + 30_000 });
    return key;
  }

  redeem(key: string, hostname: string, now = Date.now()): Launch | undefined {
    const record = this.records.get(key);
    if (!record || hostname !== editorHostname(record.target.port)) return;
    this.records.delete(key);
    return record.until > now ? record : undefined;
  }
}

export function editorHostname(port: number) { return `ide-${port}.localhost`; }

export function targetForPort(raw: string | undefined, port: unknown): Target | undefined {
  if (typeof port !== "number" || !Number.isInteger(port) || port < 1024 || port > 65535 || !raw) return;
  const item = JSON.parse(raw)[port];
  if (!item || typeof item.socket !== "string" || !isAbsolute(item.socket)
      || typeof item.passwordFile !== "string" || !isAbsolute(item.passwordFile)) return;
  return { port, socket: item.socket, passwordFile: item.passwordFile };
}

/** Only an editor folder and an optional file below it can cross into the destination URL. */
export function editorDestination(port: number, folder: string, file: string | null): string | undefined {
  if (folder.length > 500 || !/^\/workspace(?:\/[a-zA-Z0-9_-]+)*$/.test(folder)
      || (file !== null && (file.length > 500 || !/^(?:[a-zA-Z0-9_-]+\/)*[a-zA-Z0-9_-]+\.py$/.test(file)))) return;
  const url = new URL(`http://${editorHostname(port)}:${port}/`);
  url.searchParams.set("folder", folder);
  if (file) url.searchParams.set("payload", JSON.stringify([["openFile", `vscode-remote://${url.host}${folder}/${file}`]]));
  return url.href;
}

/** Use the native password login over the operator-selected Unix socket, without forwarding browser headers. */
export async function nativeSession(target: Target): Promise<string> {
  const password = (await readFile(target.passwordFile, "utf8")).replace(/\r?\n$/, "");
  if (!password || password.length > 2048) throw new Error("Editor credential unavailable");
  const form = new URLSearchParams({ password }).toString();
  return await new Promise((resolve, reject) => {
    const request = httpRequest({
      socketPath: target.socket, method: "POST", path: "/login", headers: {
        host: `${editorHostname(target.port)}:${target.port}`,
        "content-type": "application/x-www-form-urlencoded", "content-length": Buffer.byteLength(form),
      }, signal: AbortSignal.timeout(8_000),
    }, response => {
      response.resume();
      const value = response.headers["set-cookie"]?.map(item => item.split(";")[0])
        .find(item => item && /^code-server-session=[A-Za-z0-9%_.$+/=-]{1,1000}$/.test(item));
      if (response.statusCode === 302 && value) resolve(value);
      else reject(new Error("The editor did not accept its configured login"));
    });
    request.on("error", reject);
    request.end(form);
  });
}
