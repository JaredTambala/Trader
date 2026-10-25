import { afterEach, expect, it, vi } from "vitest";

function requestUrl(call: unknown) {
  return new URL(typeof call === "string" ? call : (call as Request).url);
}

afterEach(() => { vi.unstubAllGlobals(); vi.resetModules(); });

it("loads the dedicated producer comparison evidence with the existing curve bound", async () => {
  const payload = { run: { run_id: "run-a" }, scope: null, comparison_summary: null, chart: { points: [] }, review_evidence: [] };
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

it("keeps detail, chart windows and trade pages independently bounded", async () => {
  const responses = [{ run: { run_id: "run-a" } }, { run_id: "run-a", points: [] }, { run_id: "run-a", items: [] }];
  vi.stubGlobal("fetch", vi.fn().mockImplementation(async () => Response.json(responses.shift())));
  const { loadRunDetail, loadRunChart, loadRunTrades } = await import("../src/features/backtest-review/client");
  const signal = new AbortController().signal;
  await loadRunDetail(signal, "run-a");
  await loadRunChart(signal, "run-a", { start: "2026-01-01T00:00:00Z", end: "2026-01-02T00:00:00Z" });
  await loadRunTrades(signal, "run-a", 150);
  const urls = vi.mocked(fetch).mock.calls.map(([request]) => requestUrl(request));
  expect(urls[0]?.searchParams.get("section_limit")).toBe("100");
  expect(urls[1]?.pathname).toBe("/api/runs/run-a/chart");
  expect(urls[1]?.searchParams.get("max_points")).toBe("1000");
  expect(urls[1]?.searchParams.get("start")).toBe("2026-01-01T00:00:00Z");
  expect(urls[1]?.searchParams.get("end")).toBe("2026-01-02T00:00:00Z");
  expect(urls[2]?.pathname).toBe("/api/runs/run-a/trades");
  expect(urls[2]?.searchParams.get("limit")).toBe("50");
  expect(urls[2]?.searchParams.get("offset")).toBe("150");
});
