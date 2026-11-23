/**
 * Unit contract for URL selection and route ownership. No services or persistence run here.
 * It proves exact selection survives a link round-trip; resolving that selection is a service concern.
 */
import { describe, expect, it } from "vitest";
import { contextSearch, parseWorkspaceContext, WORKSPACES, workspaceForPathname, workspaceHref } from "../src/features/shell/workspace-context";

describe("workspace context contract", () => {
  it("round-trips the investigation and exact definition with supported existing context", () => {
    const query = "?conversation_id=conversation-1&definition_id=component_a123&saved_scope_id=scope-1&experiment_id=experiment-1&execution_id=execution-1&run_id=run-1&view_id=view-1";
    expect(contextSearch(parseWorkspaceContext(query))).toBe(query);
  });

  it("carries no display names, mutable latest alias, actor or command authority from a URL", () => {
    const context = parseWorkspaceContext("conversation_id=conversation-1&definition_id=component_a123&name=Spoofed&scope_id=other&requested_by=admin&revision=latest&stage=run");
    expect(contextSearch(context)).toBe("?conversation_id=conversation-1&definition_id=component_a123");
  });

  it("clears absent, empty, duplicate, overlong and control-character selections", () => {
    const context = parseWorkspaceContext(`conversation_id=&definition_id=one&definition_id=two&saved_scope_id=hello%00&run_id=${"a".repeat(257)}`);
    expect(Object.values(context)).toEqual(Array(7).fill(null));
  });

  it("encodes identifiers without turning their contents into query parameters", () => {
    expect(parseWorkspaceContext(contextSearch({ conversationId: "a&definition_id=other", definitionId: "component_1" })).conversationId).toBe("a&definition_id=other");
  });

  it("gives every product journey a distinct canonical route", () => {
    expect(new Set(WORKSPACES.map(item => item.href)).size).toBe(WORKSPACES.length);
    expect(workspaceForPathname("/signals")).toBe("signals");
    expect(workspaceForPathname("/allocation")).toBe("allocation");
    expect(workspaceForPathname("/library")).toBe("library");
    expect(workspaceForPathname("/backtests/new")).toBe("composition");
    expect(workspaceForPathname("/backtests")).toBe("backtesting");
    expect(workspaceForPathname("/experiments/experiment-1")).toBe("composition");
    expect(workspaceForPathname("/research")).toBeNull();
    expect(workspaceForPathname("/signals-spoof")).toBeNull();
  });

  it("keeps the same selected version when crossing workspace boundaries", () => {
    const context = parseWorkspaceContext("conversation_id=c1&definition_id=component_v1");
    expect(workspaceHref("signals", context)).toBe("/signals?conversation_id=c1&definition_id=component_v1");
    expect(workspaceHref("allocation", context)).toBe("/allocation?conversation_id=c1&definition_id=component_v1");
    expect(workspaceHref("library", context)).toBe("/library?conversation_id=c1&definition_id=component_v1");
  });
});
