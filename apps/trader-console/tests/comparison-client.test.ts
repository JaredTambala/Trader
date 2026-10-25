import { afterEach, expect, it, vi } from "vitest";

function requestUrl(call: unknown) {
  return new URL(typeof call === "string" ? call : (call as Request).url);
}

afterEach(() => { vi.unstubAllGlobals(); vi.resetModules(); });

it("loads the dedicated producer comparison evidence with the existing curve bound", async () => {
  const payload = { run: { run_id: "run-a" }, scope: null, comparison_summary: null, comparison_curves: [], review_evidence: [] };
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json(payload)));
  const { loadComparisonEvidence } = await import("../src/features/comparisons/client");
  await expect(loadComparisonEvidence(new AbortController().signal, "run-a")).resolves.toEqual(payload);
  const url = requestUrl(vi.mocked(fetch).mock.calls[0]?.[0]);
  expect(url.pathname).toBe("/api/runs/run-a/comparison-evidence");
  expect(url.searchParams.get("section_limit")).toBe("1000");
});

it("retains typed comparison failures without falling back to full run detail", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json({ message: "Evidence is unavailable" }, { status: 503 })));
  const { loadComparisonEvidence } = await import("../src/features/comparisons/client");
  await expect(loadComparisonEvidence(new AbortController().signal, "run-a")).rejects.toThrow("Evidence is unavailable");
  expect(fetch).toHaveBeenCalledTimes(1);
});
