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
  { key: "scout", name: "Base Scout", role: "Reads the screenshot", color: "#3CC6C9", icon: Compass },
  { key: "strategist", name: "Battle Strategist", role: "Plans the attack", color: "#A99BFF", icon: Swords },
  { key: "optimizer", name: "Village Optimizer", role: "Ranks upgrades", color: "#7BD88F", icon: Hammer },
  { key: "critic", name: "Critic / Verification", role: "Challenges and verifies", color: "#FF8A6B", icon: Gavel },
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
  Validator: { color: "#8B93A7", label: "Code check" },
  Human: { color: "#6C7BFF", label: "You" },
  System: { color: "#8B93A7", label: "System" },
};
