"use client";

import { useEffect, useState } from "react";
import { WorkbenchButton } from "../workbench/workbench";
import { activityLabel } from "./agent-activity";
import { engineeringRequest, exactReference, repairableCheck, sameReference, type Conversation, type DefinitionDetail, type Working } from "./client";
import styles from "./research-authoring.module.css";

type Request = Awaited<ReturnType<typeof engineeringRequest>>;
type Progress = {
  title: string;
  detail: string;
  tone?: "active" | "error" | "passed";
  action?: string;
  repair?: string;
  retained?: boolean;
};

function progress(conversation: Conversation, working: Working, detail: DefinitionDetail, request?: Request): Progress {
  const check = working.latest_attempt;
  const active = conversation.active_attempt;
  if (check && check.authorization_receipt_id !== working.authorization_receipt_id) {
    return {title: "Engineering outcome unconfirmed", detail: "The recorded check belongs to an earlier authorization."};
  }
  if (check?.status === "completed"
      && sameReference(exactReference(check.implementation_ref), detail.item.implementation_ref)
      && sameReference(exactReference(check.report_ref), detail.item.technical_report_ref)) {
    if (detail.item.technical === "passed")
      return {title: "Engineering checks passed", tone: "passed", detail: "Inspect the code and results before adopting this version."};
    if (detail.item.technical === "blocked")
      return {title: "Engineering check failed", tone: "error", detail: detail.technical_blockers[0] || "Inspect the check in Research review."};
  }
  if (request && active?.turn_id === request.turn.turn_id && active.status === "running") {
    const observation = conversation.agent_activities?.find(row => row.role === "strategy_engineering") ?? conversation.activity;
    const activity = observation ? activityLabel(observation) : "The worker has started. Waiting for its first update.";
    if (request.turn.intent === "check_retained")
      return {title: "Checking saved candidate", tone: "active", detail: "Trader is verifying the saved file and running the independent checks."};
    return {title: "Engineering request running", tone: "active",
      detail: check?.status === "failed" ? `Correcting a failed check. ${activity}` : activity};
  }
  if (request?.attempt_status === "reserved") {
    return {title: "Engineering queued", tone: "active", detail: "Request saved. Waiting for the worker."};
  }
  if (check) {
    const repair = !active && repairableCheck(working, request ?? null);
    const remaining = working.remaining_checks;
    if (repair && request?.turn.intent === "execute"
        && Date.parse(request.turn.created_at) > Date.parse(check.created_at)
        && /model_call_failed/i.test(request.reply ?? "")) {
      return {title: "Engineering correction stopped", tone: "error",
        detail: "The model stopped before the next check. Trader can verify whether a saved correction is available.",
        action: "Check saved candidate", repair: repair.reservation_id, retained: true};
    }
    if (check.status === "failed") return {
      title: "Engineering check failed", tone: "error",
      detail: [
        detail.technical_blockers[0] || "Open Research review to inspect the failed attempt.",
        remaining == null ? "Remaining permission unconfirmed." : `${remaining} authorized check${remaining === 1 ? "" : "s"} left.`,
      ].join(" "),
      ...(repair && {action: "Correct and recheck", repair: repair.reservation_id}),
    };
    return {title: "Check outcome pending", detail: "Trader has recorded an attempt but has no verified result yet."};
  }
  if (request === undefined) return {title: "Checking Engineering status", detail: "Reading the saved request."};
  if (!request) return active
    ? {title: "Engineering authorized", detail: "Another request is active in this conversation."}
    : {title: "Engineering authorized", detail: "No start request recorded here.", action: "Start authorized Engineering"};
  if (request.attempt_status === "failed") return {
    title: "Engineering stopped", tone: "error",
    detail: /mcp[ _]envelope[ _]invalid/i.test(request.reply ?? "")
      ? "Trader rejected a tool response before checking the code. Permission is still saved."
      : "No implementation check was recorded. Permission is still saved.",
    action: active ? undefined : "Retry Engineering",
  };
  if (request.attempt_status === "cancelled" || ["stale", "cancelled"].includes(request.dispatch?.status ?? "")) {
    return {title: "Engineering stopped", detail: request.dispatch?.reason || "The request is no longer active."};
  }
  if (["ready", "queued"].includes(request.dispatch?.status ?? "")) {
    return {title: "Engineering queued", tone: "active", detail: "Request saved. Waiting for the worker."};
  }
  return {title: "Engineering outcome unconfirmed", detail: "No verified result is available. Inspect the conversation before retrying."};
}

/** Read the recorded request again as the workspace refreshes. Rendering never dispatches work. */
export function EngineeringStatus({ conversation, working, detail, submitting, busy, start }: {
  conversation: Conversation; working: Working; detail: DefinitionDetail; submitting: boolean; busy: boolean; start(repair?: string, retained?: boolean): Promise<boolean>;
}) {
  const [read, setRead] = useState<{sequence: number; request: Request}>();
  const [unavailable, setUnavailable] = useState(false);
  const sequence = conversation.snapshot.last_turn_sequence;
  useEffect(() => {
    if (working.latest_attempt?.status === "completed") return;
    const controller = new AbortController();
    engineeringRequest(conversation, working, controller.signal).then(request => {
      if (!controller.signal.aborted) { setRead({sequence, request}); setUnavailable(false); }
    }).catch(() => { if (!controller.signal.aborted) setUnavailable(true); });
    return () => controller.abort();
  }, [conversation, working, sequence]);
  const request = read?.sequence === sequence ? read.request : undefined;
  const status: Progress = submitting
    ? {title: "Starting Engineering", tone: "active", detail: "Confirming the request for this version."}
    : unavailable && !working.latest_attempt
      ? {title: "Engineering status unavailable", detail: "Checking again on the next refresh."}
      : progress(conversation, working, detail, request);
  return <div className={styles.engineeringStatus} data-tone={status.tone}>
    <div role="status" aria-live="polite" aria-atomic="true">
      <strong>{status.title}</strong><span>{status.detail}</span>
    </div>
    {status.action && <WorkbenchButton disabled={busy || unavailable} onClick={() => void start(status.repair, status.retained)}>{status.action}</WorkbenchButton>}
    {status.tone === "error" && request?.reply && <details><summary>Agent report</summary><p>{request.reply}</p></details>}
  </div>;
}
