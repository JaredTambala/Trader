import createClient from "openapi-fetch";
import type { components, paths } from "../../generated/api";

const client = createClient<paths>({ baseUrl: typeof window === "undefined" ? "" : window.location.origin, cache: "no-store" });
export type RegisteredStrategyOption = components["schemas"]["CandidateImplementationOption"];
export type RegisteredStrategyPatch = {
  strategy_profile_id: string;
  strategy_catalogue_version: string;
  strategy_parameters: Record<string, unknown>;
  strategy_implementation_lineage: components["schemas"]["ImplementationLineage"];
};

export async function loadRegisteredStrategies(signal: AbortSignal, offset = 0) {
  const result = await client.GET("/api/strategy-candidates/implementations", { signal, params: { query: { kind: "strategy", limit: 20, offset } } });
  if (!result.response.ok || !result.data) throw new Error("Registered strategies could not be loaded. Sign in and retry.");
  return result.data;
}

export function registeredStrategyPatch(option: RegisteredStrategyOption, parameters?: Record<string, unknown>): RegisteredStrategyPatch {
  if (option.status !== "admitted" || option.execution_profile !== "linux_bwrap" || !option.lineage) {
    throw new Error("Choose an admitted isolated Python strategy.");
  }
  const properties = (option.parameter_schema?.properties ?? {}) as Record<string, { default?: unknown }>;
  return {
    strategy_profile_id: option.lineage.profile_id,
    strategy_catalogue_version: "registered-python-1",
    strategy_parameters: parameters ?? Object.fromEntries(Object.entries(properties).filter(([, value]) => Object.hasOwn(value, "default")).map(([key, value]) => [key, value.default])),
    strategy_implementation_lineage: option.lineage,
  };
}

export function registeredDraftAvailable(profileId: string, lineage: components["schemas"]["ImplementationLineage"] | null | undefined): boolean {
  return Boolean(lineage && profileId === lineage.profile_id && profileId === `registered:${lineage.implementation_version_id}` && lineage.validation_report.status === "passed");
}
