import { Pause, Play, Timer } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Toggle } from "@/components/ui/toggle";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { BudgetMeter } from "@/components/war-room/BudgetMeter";
import { OverrideDialog } from "@/components/war-room/OverrideDialog";
import { ReplanDialog } from "@/components/war-room/ReplanDialog";
import type { Connection } from "@/hooks/useRunEvents";
import { countdown } from "@/lib/time";
import type { Run, Usage } from "@/lib/types";

interface Props {
  run: Run | null;
  usage: Usage | null;
  connection: Connection;
  mode: "live" | "replay";
  onMode: (m: "live" | "replay") => void;
  now: number;
  onPause: () => void;
  onResume: () => void;
}

function WarCountdown({ run, now }: { run: Run | null; now: number }) {
  const war = run?.schedule?.war_windows?.[0];
  if (!war) {
    return (
      <Tooltip>
        <TooltipTrigger
          render={
            <span
              className="flex items-center gap-1 font-mono text-xs text-muted-foreground"
              // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex -- focusable on purpose so keyboard users can reach this tooltip or detail
              tabIndex={0}
            />
          }
        >
          <Timer className="size-3.5" aria-hidden /> War: Unknown
        </TooltipTrigger>
        <TooltipContent>
          The war time is read from a village run. Battle runs do not store it.
        </TooltipContent>
      </Tooltip>
    );
  }
  const starting = war.state === "preparation";
  return (
    <span className="flex items-center gap-1 font-mono text-xs" aria-live="off">
      <Timer className="size-3.5" aria-hidden /> {starting ? "War starts in" : "War ends in"}{" "}
      <strong>{countdown(starting ? war.start : war.end, now)}</strong>
    </span>
  );
}

export function TopBar({ run, usage, connection, mode, onMode, now, onPause, onResume }: Props) {
  const paused = run?.status === "paused";
  const pausing = run?.status === "running" && run.pause_requested;
  const canPause = run?.status === "running" && !run.pause_requested;
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-xl border border-border bg-card p-3">
      <div className="flex flex-wrap items-center gap-2">
        <Badge variant="outline">
          {run?.player_name
            ? `${run.player_name} ${run.player_tag ?? ""}`
            : (run?.player_tag ?? "Player: Unknown")}
        </Badge>
        <Badge variant="outline">{run?.clan_tag ? `Clan ${run.clan_tag}` : "Clan: Unknown"}</Badge>
        {run && (
          <Badge variant="outline" className="capitalize">
            {run.kind ?? "battle"} · {run.status.replaceAll("_", " ")}
          </Badge>
        )}
      </div>
      <WarCountdown run={run} now={now} />
      <div className="ml-auto flex flex-wrap items-center gap-3">
        <div
          role="group"
          aria-label="Event source"
          className="flex rounded-lg border border-border p-0.5"
        >
          <Toggle
            size="sm"
            pressed={mode === "live"}
            onPressedChange={() => onMode("live")}
            aria-label="Live"
          >
            <span
              className={`mr-1 size-2 rounded-full ${connection === "live" ? "bg-success" : "bg-warning"}`}
              aria-hidden
            />{" "}
            Live
          </Toggle>
          <Toggle
            size="sm"
            pressed={mode === "replay"}
            onPressedChange={() => onMode("replay")}
            aria-label="Replay"
          >
            Replay
          </Toggle>
        </div>
        {usage?.replay_mode && <Badge variant="outline">Server: Replay</Badge>}
        <BudgetMeter usage={usage} />
        {paused ? (
          <Button size="sm" onClick={onResume}>
            <Play /> Resume
          </Button>
        ) : (
          <Button size="sm" variant="secondary" onClick={onPause} disabled={!canPause}>
            <Pause /> {pausing ? "Pausing…" : "Pause"}
          </Button>
        )}
        <OverrideDialog run={run} />
        <ReplanDialog run={run} />
      </div>
    </div>
  );
}
