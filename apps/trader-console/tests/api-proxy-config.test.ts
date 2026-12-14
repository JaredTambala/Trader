/** Configuration boundary for the fixed upstream and finite workflow forwarding ceiling.
 * No server or database is started here; the real SPY browser campaign proves long source verification crosses it.
 */
import { afterEach, expect, it, vi } from "vitest";

afterEach(() => { vi.unstubAllEnvs(); vi.resetModules(); });

it("forwards only declared resources to the configured origin with a finite source-verification ceiling", async () => {
  vi.stubEnv("TRADER_CONSOLE_API_ORIGIN", "http://127.0.0.1:39999");
  vi.resetModules();
  const { default: config } = await import("../next.config");
  expect(config.experimental?.proxyTimeout).toBe(70_000);
  expect(config.experimental?.proxyClientMaxBodySize).toBe("32mb");
  const rewrites = await config.rewrites!();
  expect(Array.isArray(rewrites)).toBe(true);
  if (!Array.isArray(rewrites)) throw new Error("Expected the explicit rewrite list");
  expect(rewrites).toContainEqual({ source: "/api/market-data/qualifications/:qualification_id", destination: "http://127.0.0.1:39999/api/market-data/qualifications/:qualification_id" });
  expect(rewrites).toContainEqual({ source: "/api/data-scopes/:saved_scope_id", destination: "http://127.0.0.1:39999/api/data-scopes/:saved_scope_id" });
  expect(rewrites).toContainEqual({ source: "/api/named-experiments", destination: "http://127.0.0.1:39999/api/named-experiments" });
  expect(rewrites).toContainEqual({ source: "/api/named-experiments/:experiment_id", destination: "http://127.0.0.1:39999/api/named-experiments/:experiment_id" });
  for (const suffix of ["", "/:attachment_id", "/:attachment_id/retry"]) {
    const path = "/api/research/source-attachments" + suffix;
    expect(rewrites).toContainEqual({ source: path, destination: "http://127.0.0.1:39999" + path });
  }
  expect(rewrites.every((route) => route.destination === `http://127.0.0.1:39999${route.source}`)).toBe(true);
  expect(rewrites.some((route) => route.source.includes(":path*"))).toBe(false);
});

it.each(["file:///tmp/upstream", "https://api.example.test/extra-path", "https://api.example.test/?upstream=other"])("rejects unsupported upstream authority %s", async (origin) => {
  vi.stubEnv("TRADER_CONSOLE_API_ORIGIN", origin);
  vi.resetModules();
  await expect(import("../next.config")).rejects.toThrow("TRADER_CONSOLE_API_ORIGIN must be an HTTP(S) origin without credentials or a path");
});
