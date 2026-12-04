import { Download } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { RulesBadge } from "@/components/war-room/RulesBadge";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import type { Run, ScoutMap } from "@/lib/types";

const RISK_COLOUR = {
  Low: "text-success border-success",
  Medium: "text-warning border-warning",
  High: "text-danger border-danger",
} as const;

interface Props {
  run: Run;
  scout: ScoutMap | null;
  onExport: () => void;
  exporting: boolean;
}

export function BlueprintHeader({ run, scout, onExport, exporting }: Props) {
  const script = run.script;
  const entry = script?.entry.side;
  const verdict =
    run.script_status === "approved"
      ? { text: "Approved", cls: "text-success border-success" }
      : run.script_status === "accepted_with_issues"
        ? { text: "Accepted with issues", cls: "text-warning border-warning" }
        : null;
  return (
    <header className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-border px-4 py-2">
      <div className="min-w-0">
        <h1 className="font-title text-[length:var(--text-title)] leading-tight">
          Attack blueprint
        </h1>
        <p className="text-xs text-muted-foreground">
          Enemy base,{" "}
          <span className="font-mono">
            Town Hall {scout?.town_hall ?? run.town_hall ?? "Unknown"}
          </span>{" "}
          · planned for {run.player_name ?? run.player_tag ?? "Unknown"}
        </p>
      </div>

      {script && (
        <ul className="flex items-center gap-1" aria-label="Entry side scores">
          {script.entry.scores.map((s) => (
            <li key={s.side}>
              <Tooltip>
                <TooltipTrigger
                  render={
                    <span
                      // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex -- focusable on purpose so keyboard users can reach this tooltip or detail
                      tabIndex={0}
                      className={`flex items-center gap-1 rounded-lg border px-2 py-1 font-mono text-xs outline-none focus-visible:ring-2 focus-visible:ring-ring ${s.side === entry ? "border-foreground bg-raised" : "border-border"}`}
                    />
                  }
                >
                  {s.side}
                  <span className="text-muted-foreground">o'clock</span>{" "}
                  <span className="tabular-nums">{s.score}</span>
                </TooltipTrigger>
                <TooltipContent>
                  {s.total} key defenses on this side. {script.entry.rule}
                  {s.side === entry ? ` Chosen: ${script.entry.reason}` : ""}
                </TooltipContent>
              </Tooltip>
            </li>
          ))}
        </ul>
      )}

      <div className="ml-auto flex flex-wrap items-center gap-2">
        {run.risk ? (
          <Tooltip>
            <TooltipTrigger
              render={
                <span
                  // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex -- focusable on purpose so keyboard users can reach this tooltip or detail
                  tabIndex={0}
                  className={`rounded-lg border px-2 py-1 text-xs outline-none focus-visible:ring-2 focus-visible:ring-ring ${RISK_COLOUR[run.risk.level]}`}
                />
              }
            >
              Risk: {run.risk.level}{" "}
              <span className="font-mono tabular-nums">
                {run.risk.points}/{run.risk.max_points}
              </span>
            </TooltipTrigger>
            <TooltipContent className="max-w-sm">
              <p className="mb-1">{run.risk.disclaimer}</p>
              <ul className="space-y-1">
                {run.risk.factors.map((f) => (
                  <li key={f.id}>
                    {f.label}: <span className="font-mono">{f.value}</span> ({f.points}/{f.max})
                  </li>
                ))}
              </ul>
            </TooltipContent>
          </Tooltip>
        ) : (
          <Badge variant="outline">Risk: Unknown</Badge>
        )}
        <RulesBadge run={run} />
        {verdict ? (
          <Badge variant="outline" className={verdict.cls}>
            Critic: {verdict.text}
          </Badge>
        ) : (
          <Badge variant="outline">Critic: not reviewed yet</Badge>
        )}
        <Button variant="secondary" size="sm" onClick={onExport} disabled={!script || exporting}>
          <Download /> {exporting ? "Exporting…" : "Export PNG"}
        </Button>
      </div>
    </header>
  );
}
