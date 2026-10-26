import { describe, expect, it } from "vitest";
import { contextSearch, parseWorkspaceContext, stageForPathname } from "../src/features/shell/workspace-context";

describe("workspace context contract", () => {
  it("hydrates the existing Console identifiers and ignores unrelated query state", () => {
    expect(parseWorkspaceContext("saved_scope_id=scope-1&experiment_id=experiment-1&foo=ignored", "/backtests/new")).toEqual({
      savedScopeId: "scope-1",
      experimentId: "experiment-1",
      executionId: null,
      runId: null,
      comparisonViewId: null,
      stage: "build",
    });
  });

  it("serializes only identifiers understood by the existing routes", () => {
    expect(contextSearch({ savedScopeId: "scope-1", experimentId: "experiment-1", executionId: null, runId: "run-1", comparisonViewId: "view-1", stage: "review" })).toBe("?saved_scope_id=scope-1&experiment_id=experiment-1&run_id=run-1&view_id=view-1");
  });

  it("maps route entry points to the shared workflow stages", () => {
    expect(stageForPathname("/data")).toBe("data");
    expect(stageForPathname("/experiments/experiment-1")).toBe("build");
    expect(stageForPathname("/backtests/new")).toBe("build");
    expect(stageForPathname("/backtests")).toBe("review");
    expect(stageForPathname("/comparisons")).toBe("compare");
  });

  it("treats a submitted authoring execution as the Run stage", () => {
    expect(parseWorkspaceContext("execution_id=execution-1", "/backtests/new").stage).toBe("run");
  });
});
