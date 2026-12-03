import type { Conversation } from "./client";

export const roles: Record<string, string> = {
  human: "You", research_coordinator: "Research Supervisor", data_research: "Data Research",
  quant_methods_agent: "Quantitative Methods", strategy_engineering: "Strategy Engineering",
};

export function activityLabel(activity: NonNullable<Conversation["activity"]>) {
  const role = roles[activity.role] ?? activity.role.replaceAll("_", " ");
  const name = activity.tool_name?.replace(/^research_/, "").replaceAll("_", " ");
  const tool = name && name.charAt(0).toUpperCase() + name.slice(1);
  switch (activity.stage) {
    case "working": return `${role} is working.`;
    case "model_failed": return `${role} model call failed.`;
    case "returned": return `${role} returned findings.`;
    case "tool_started": return `${role} · ${tool} in progress`;
    case "tool_completed": return `${role} · ${tool} completed`;
    case "tool_failed": return `${role} · ${tool} failed`;
  }
}

export function AgentActivity({ conversation }: { conversation: Conversation }) {
  if (conversation.active_attempt?.status !== "running") return null;
  const observations = conversation.agent_activities ?? [];
  if (!observations.length) {
    return <p>{conversation.activity ? activityLabel(conversation.activity) : "Waiting for the first agent update."}</p>;
  }
  return <ul aria-label="Latest activity by agent">{observations.map(observation =>
    <li key={observation.role}>{activityLabel(observation)}{" · "}
      <time dateTime={observation.observed_at}>{new Date(observation.observed_at).toLocaleTimeString()}</time>
    </li>
  )}</ul>;
}
