import { client } from "../connection/client";
import type { components } from "../../generated/api";

export type LibraryItem = components["schemas"]["ComponentLibraryItem"];
export type LibraryPage = components["schemas"]["ComponentLibraryPage"];
export type LibraryQuery = {
  search: string;
  kind?: "signal" | "composite" | "allocation";
  formal?: "unchecked" | "passed" | "blocked";
  technical?: "unchecked" | "passed" | "blocked";
  human?: "undecided" | "adopted" | "rejected";
  sort: "newest" | "name";
  cursor?: string;
  limit: number;
};

/** Retain only the service's declared filter vocabulary in a shareable URL. */
export function libraryQuery(params: URLSearchParams): LibraryQuery {
  function choice<T extends string>(key: string, values: readonly T[]): T | undefined {
    const input = params.get(key);
    if (!input) return undefined;
    if (params.getAll(key).length !== 1 || !values.includes(input as T)) throw new Error(`Invalid ${key} filter. Clear filters to continue.`);
    return input as T;
  }
  return {
    search: params.get("search") ?? "", kind: choice("kind", ["signal", "composite", "allocation"]),
    formal: choice("formal", ["unchecked", "passed", "blocked"]),
    technical: choice("technical", ["unchecked", "passed", "blocked"]),
    human: choice("human", ["undecided", "adopted", "rejected"]),
    sort: choice("sort", ["newest", "name"]) ?? "newest", cursor: params.get("cursor") || undefined, limit: 30,
  };
}

/** The server supplies membership and ordering; the browser never filters a partial collection. */
export async function loadLibrary(params: URLSearchParams, signal?: AbortSignal): Promise<LibraryPage> {
  const query = libraryQuery(params);
  const history = params.get("history");
  const result = history
    ? await client.GET("/api/library/components/{definition_id}/history", { params: { path: { definition_id: history }, query }, signal })
    : await client.GET("/api/library/components", { params: { query }, signal });
  if (result.data) return result.data;
  throw new Error(result.error?.message ?? (result.response.status === 401 ? "Sign in through Connection to open your Library." : "The Library is unavailable. Refresh to try again."));
}
