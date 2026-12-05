import { ChevronsUp, Castle, Crown, Hammer, Users, Zap } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import type { TimelineStep } from "@/lib/types";

export const fmtTime = (s: number) =>
  `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

const ICON: Record<TimelineStep["kind"], { icon: LucideIcon; label: string; colour: string }> = {
  troop: { icon: Users, label: "Troops", colour: "text-map-entry" },
  spell: { icon: Zap, label: "Spell", colour: "text-map-spell" },
  hero: { icon: Crown, label: "Hero", colour: "text-map-hero" },
  ability: { icon: ChevronsUp, label: "Hero ability", colour: "text-map-hero" },
  siege: { icon: Hammer, label: "Siege machine", colour: "text-map-entry" },
  castle: { icon: Castle, label: "Clan Castle", colour: "text-map-entry" },
};

interface Props {
  steps: TimelineStep[];
  time: number;
  onHover: (step: TimelineStep | null) => void;
  onJump: (step: TimelineStep) => void;
}

/** The attack script as a vertical timeline. Steps after the replay position are dimmed. */
export function ScriptTimeline({ steps, time, onHover, onJump }: Props) {
  const current = steps.reduce((last, s, i) => (s.second <= time ? i : last), -1);
  return (
    <ol className="relative space-y-1 border-l border-border pl-4" aria-label="Attack script">
      {steps.map((s, i) => {
        const { icon: Icon, label, colour } = ICON[s.kind];
        const future = s.second > time;
        return (
          <li key={i} className="relative">
            <span
              className={`absolute -left-[21px] top-3 size-2.5 rounded-full border border-border ${i === current ? "bg-primary" : "bg-surface"}`}
              aria-hidden
            />
            <button
              type="button"
              onMouseEnter={() => onHover(s)}
              onMouseLeave={() => onHover(null)}
              onFocus={() => onHover(s)}
              onBlur={() => onHover(null)}
              onClick={() => onJump(s)}
              aria-current={i === current ? "step" : undefined}
              className={`w-full rounded-lg px-2 py-2 text-left outline-none transition-colors duration-[var(--dur)] ease-out hover:bg-raised focus-visible:ring-2 focus-visible:ring-ring ${i === current ? "bg-raised" : ""}`}
            >
              <div className="flex items-start gap-2">
                <span className="w-10 shrink-0 pt-0.5 font-mono text-xs tabular-nums text-muted-foreground">
                  {fmtTime(s.second)}
                </span>
                <Icon className={`mt-0.5 size-4 shrink-0 ${colour}`} aria-label={label} />
                <div className="min-w-0 space-y-1">
                  {/* Steps the replay has not reached yet are shown in the muted colour (still at least 4.5:1). */}
                  <p className={future ? "text-sm text-muted-foreground" : "text-sm"}>{s.text}</p>
                  <p className="text-xs text-muted-foreground">{s.why}</p>
                  {s.estimated && (
                    <p className="text-xs text-warning">
                      Time is an estimate: it depends on a condition.
                    </p>
                  )}
                </div>
              </div>
            </button>
          </li>
        );
      })}
    </ol>
  );
}
