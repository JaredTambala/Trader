import type { ResearchCommand } from "./client";

export function recoveryKey(principal: string, scope: string): string {
  return `trader:research-command:${encodeURIComponent(principal)}:${encodeURIComponent(scope)}`;
}

/** Keep only this tab's deliberate public command, never credentials or a provider transcript. */
export function retainCommand(key: string, command: ResearchCommand): void {
  sessionStorage.setItem(key, JSON.stringify(command));
}

export function restoreCommand(key: string): ResearchCommand | null {
  const text = sessionStorage.getItem(key);
  if (!text) return null;
  try {
    const value = JSON.parse(text);
    if (value && ["conversation", "create", "open", "revision", "check", "decision"].includes(value.kind) && value.body && typeof value.body === "object") return value as ResearchCommand;
  } catch { /* A damaged local draft cannot authorize or reconstruct a command. */ }
  sessionStorage.removeItem(key);
  return null;
}
