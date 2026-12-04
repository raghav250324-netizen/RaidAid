import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { Card, CardContent } from "@/components/ui/card";
import { AGENTS } from "@/lib/agents";
import { agentStatus } from "@/lib/status";
import type { AgentEvent, Run, ScoutMap } from "@/lib/types";

const STATE_LABEL = {
  idle: "Idle",
  working: "Working",
  done: "Done",
  waiting: "Needs you",
  error: "Error",
  na: "Not in this run",
} as const;

export function AgentRoster({
  events,
  run,
  scout,
}: {
  events: AgentEvent[];
  run: Run | null;
  scout: ScoutMap | null;
}) {
  return (
    <section aria-label="Agent roster" className="grid gap-3 sm:grid-cols-2 xl:grid-cols-1">
      {AGENTS.map((agent) => {
        const status = agentStatus(agent.key, events, run, scout);
        const Icon = agent.icon;
        return (
          <Card
            key={agent.key}
            className={status.state === "na" ? "border-dashed" : ""}
            style={{ borderTop: `3px solid ${agent.color}` }}
          >
            <CardContent className="space-y-2 p-4">
              <div className="flex items-center gap-2">
                <Icon className="size-5" style={{ color: agent.color }} aria-hidden />
                <h3 className="text-sm font-semibold" style={{ color: agent.color }}>
                  {agent.name}
                </h3>
              </div>
              <p className="text-xs text-muted-foreground">{agent.role}</p>
              <Tooltip>
                <TooltipTrigger
                  // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex -- focusable on purpose so keyboard users can reach this tooltip or detail
                  render={<p className="flex items-center gap-2 text-sm" tabIndex={0} />}
                >
                  <span
                    aria-hidden
                    className={`size-2 shrink-0 rounded-full ${status.state === "working" ? "animate-pulse" : ""}`}
                    style={{
                      background:
                        status.state === "error"
                          ? "var(--danger)"
                          : status.state === "waiting"
                            ? "var(--warning)"
                            : status.state === "done"
                              ? "var(--success)"
                              : status.state === "working"
                                ? agent.color
                                : "var(--text-muted)",
                    }}
                  />
                  <span className="font-medium">{STATE_LABEL[status.state]}</span>
                  <span className="truncate text-muted-foreground">
                    {status.state === "idle" || status.state === "na" ? "" : status.text}
                  </span>
                </TooltipTrigger>
                <TooltipContent>{status.text}</TooltipContent>
              </Tooltip>
            </CardContent>
          </Card>
        );
      })}
    </section>
  );
}
