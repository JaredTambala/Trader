"use client";

import { useEffect, useState, type ReactNode } from "react";
import { client } from "./client";
import type { components } from "../../generated/api";

type Check = components["schemas"]["WorkflowCheck"];

function useWorkflows() {
  const [checks, setChecks] = useState<Check[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(10_000)]);
    void client.GET("/health/workflows", { signal }).then(({ data }) => {
      if (controller.signal.aborted) return;
      if (!data) throw new Error("Workflow checks unavailable");
      setChecks(data); setFailed(false);
    }).catch(() => { if (!controller.signal.aborted) { setChecks(null); setFailed(true); } });
    return () => controller.abort();
  }, [revision]);
  return { checks, failed, refresh: () => { setChecks(null); setFailed(false); setRevision(value => value + 1); } };
}

/** Storage availability gates commands; worker observation never grants execution authority. */
export function WorkflowGate({ required, children, worker = false }: { required: string[]; children: ReactNode; worker?: boolean }) {
  const { checks, failed, refresh } = useWorkflows();
  const blocked = required.filter(key => checks?.find(check => check.key === key)?.status !== "available");
  const workerCheck = worker ? checks?.find(check => check.key === "backtest_worker") : null;
  return <section aria-label="Workflow availability">
    {!checks && <p role="status">{failed ? "Availability checks failed. Restore the API connection and retry." : "Checking workflow storage…"}</p>}
    {checks && blocked.map(key => <p role="status" key={key}>{checks.find(check => check.key === key)?.detail ?? `Availability of ${key.replaceAll("_", " ")} could not be checked.`}</p>)}
    {workerCheck && <p>{workerCheck.label}: {workerCheck.detail}</p>}
    {(failed || (checks && blocked.length > 0)) && <button type="button" onClick={refresh}>Refresh availability</button>}
    <fieldset disabled={!checks || blocked.length > 0} style={{ border: 0, padding: 0, margin: 0, minWidth: 0 }}>{children}</fieldset>
  </section>;
}

export function WorkflowStatus() {
  const { checks, failed, refresh } = useWorkflows();
  return <section aria-label="Workflow availability"><h2>Workflow availability</h2>
    <p>Storage checks are prerequisites. Each request still validates its data, configuration and authority.</p>
    {!checks && <p role="status">{failed ? "Workflow checks failed." : "Checking workflow storage…"}</p>}
    <dl>{checks?.map(check => <div key={check.key}><dt><strong>{check.label}</strong> · {check.status}</dt><dd>{check.detail}</dd></div>)}</dl>
    <button type="button" onClick={refresh}>Refresh availability</button>
  </section>;
}
