import { Compass, Gavel, Hammer, Swords, type LucideIcon } from "lucide-react";

export type AgentKey = "scout" | "strategist" | "optimizer" | "critic";

export interface AgentInfo {
  key: AgentKey;
  name: string;
  role: string;
  color: string;
  icon: LucideIcon;
}

// Colors from CLAUDE.md. Always shown together with the name or icon.
export const AGENTS: AgentInfo[] = [
  { key: "scout", name: "Base Scout", role: "Reads the screenshot", color: "var(--agent-scout)", icon: Compass },
  { key: "strategist", name: "Battle Strategist", role: "Plans the attack", color: "var(--agent-strategist)", icon: Swords },
  { key: "optimizer", name: "Village Optimizer", role: "Ranks upgrades", color: "var(--agent-optimizer)", icon: Hammer },
  { key: "critic", name: "Critic / Chief Reviewer", role: "Challenges, verifies and signs off", color: "var(--agent-critic)", icon: Gavel },
];

export const AGENT_BY_NAME: Record<string, AgentKey> = {
  "Base Scout": "scout",
  "Battle Strategist": "strategist",
  "Village Optimizer": "optimizer",
  Critic: "critic",
};

export const agentByKey = (key: AgentKey) => AGENTS.find((a) => a.key === key)!;

// Non-agent sources of events. Code checks and the human are not agents, so they get neutral styling.
export const SYSTEM_STYLE: Record<string, { color: string; label: string }> = {
  Validator: { color: "var(--text-muted)", label: "Code check" },
  Human: { color: "var(--text)", label: "You" },
  System: { color: "var(--text-muted)", label: "System" },
  Memory: { color: "var(--text-muted)", label: "Memory" },
};
