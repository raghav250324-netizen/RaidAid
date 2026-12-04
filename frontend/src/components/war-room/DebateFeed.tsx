import { useEffect, useRef } from "react";
import { AlertTriangle, ArrowRight, Bot, Check, CircleAlert, X } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ScrollArea } from "@/components/ui/scroll-area";
import { AGENT_BY_NAME, SYSTEM_STYLE, agentByKey } from "@/lib/agents";
import type { Change } from "@/lib/diff";
import { timeOf } from "@/lib/time";
import type {
  AgentEvent,
  Conflict,
  ConflictNote,
  Objection,
  ReplanCard,
  Run,
  ValidatorError,
} from "@/lib/types";

const SEVERITY: Record<Objection["severity"], string> = {
  high: "var(--danger)",
  medium: "var(--warning)",
  low: "var(--text-muted)",
};

function ChangeChips({ changes }: { changes: Change[] }) {
  if (changes.length === 0) return null;
  return (
    <ul className="mt-2 flex flex-wrap gap-1" aria-label="Changes">
      {changes.map((c) => (
        <li
          key={c.field}
          className="flex items-center gap-1 rounded-full border border-border bg-background px-2 py-0.5 font-mono text-[11px]"
        >
          <span className="text-muted-foreground">{c.field}</span>
          <span className="text-danger line-through decoration-1">{c.from}</span>
          <ArrowRight className="size-3 text-muted-foreground" aria-label="changed to" />
          <span className="text-success">{c.to}</span>
        </li>
      ))}
    </ul>
  );
}

function ObjectionCard({ o }: { o: Objection }) {
  return (
    <div
      className="rounded-lg border bg-background p-2 text-sm"
      style={{ borderColor: `color-mix(in srgb, ${SEVERITY[o.severity]} 50%, transparent)` }}
    >
      <div className="flex items-center gap-2">
        <Badge
          variant="outline"
          style={{ color: SEVERITY[o.severity], borderColor: SEVERITY[o.severity] }}
        >
          {o.severity}
        </Badge>
        <span className="font-mono text-[11px] text-muted-foreground">
          {o.id} · {o.target_field}
        </span>
      </div>
      <p className="mt-1">{o.text}</p>
    </div>
  );
}

function ConflictCard({ conflict, note }: { conflict: Conflict; note?: ConflictNote }) {
  return (
    <div className="rounded-lg border border-warning/60 bg-background p-2 text-sm">
      <div className="flex items-center gap-2">
        <AlertTriangle className="size-4 text-warning" aria-hidden />
        <span className="font-medium">{conflict.item}</span>
        <span className="font-mono text-[11px] text-muted-foreground">
          {conflict.id} · {conflict.type.replaceAll("_", " ")}
        </span>
      </div>
      <p className="mt-1 text-muted-foreground">{conflict.detail}</p>
      {note ? (
        <div className="mt-2 space-y-1 border-t border-border pt-2">
          <p>{note.explanation}</p>
          <p className="flex flex-wrap items-center gap-2">
            <Badge className="bg-agent-critic text-primary-foreground">
              Change the {note.change === "battle_plan" ? "battle plan" : "village plan"}
            </Badge>
            <span className="text-muted-foreground">{note.suggestion}</span>
          </p>
        </div>
      ) : (
        <p className="mt-2 text-xs text-muted-foreground">
          The Critic gave no explanation for this conflict.
        </p>
      )}
    </div>
  );
}

function Body({ event, changes }: { event: AgentEvent; changes: Change[] }) {
  const d = event.data as Record<string, unknown>;
  if (event.type === "verdict") {
    const objections = (d.objections as Objection[] | undefined) ?? [];
    return (
      <div className="space-y-2">
        <p>{event.text}</p>
        {objections.map((o) => (
          <ObjectionCard key={o.id} o={o} />
        ))}
      </div>
    );
  }
  if (event.type === "validation") {
    const errors = (d.errors as ValidatorError[] | undefined) ?? [];
    return (
      <div className="space-y-2">
        <p>{event.text}</p>
        {errors.map((e, i) => (
          <p key={i} className="flex gap-2 rounded-lg border border-danger/60 bg-background p-2">
            <CircleAlert className="mt-0.5 size-4 shrink-0 text-danger" aria-hidden />
            <span>
              <span className="font-mono text-[11px] text-muted-foreground">{e.field}</span>{" "}
              {e.text}
            </span>
          </p>
        ))}
      </div>
    );
  }
  if (event.type === "conflicts") {
    const conflicts = (d.conflicts as Conflict[] | undefined) ?? [];
    const notes = (d.notes as ConflictNote[] | undefined) ?? [];
    return (
      <div className="space-y-2">
        <p>{event.text}</p>
        {conflicts.map((c) => (
          <ConflictCard key={c.id} conflict={c} note={notes.find((n) => n.conflict_id === c.id)} />
        ))}
      </div>
    );
  }
  if (event.type === "memory") {
    const lessons = (d.lessons as { id: number; text: string }[] | undefined) ?? [];
    return (
      <div className="space-y-2">
        <p>{event.text}</p>
        <ul className="flex flex-wrap gap-1" aria-label="Lessons used">
          {lessons.map((l) => (
            <li
              key={l.id}
              title={l.text}
              className="rounded-full border border-border bg-background px-2 py-0.5 font-mono text-[11px]"
            >
              Memory: lesson #{l.id}
            </li>
          ))}
        </ul>
        {lessons.map((l) => (
          <p key={l.id} className="text-xs text-muted-foreground">
            #{l.id}: {l.text}
          </p>
        ))}
      </div>
    );
  }
  if (event.type === "budget_stop") return <p className="text-danger">{event.text}</p>;
  if (event.type === "replan") {
    const card = d as unknown as ReplanCard;
    return (
      <div className="space-y-2">
        <p className="text-xs text-muted-foreground">Re-plan after: {card.surprise_text}</p>
        <p>{card.summary}</p>
        <ol className="list-decimal space-y-1 pl-5">
          {card.actions.map((a, i) => (
            <li key={i}>
              {a.text}{" "}
              <span className="font-mono text-[11px] text-muted-foreground">
                {[a.spell, a.hero, a.box_id].filter(Boolean).join(" · ")}
              </span>
            </li>
          ))}
        </ol>
        <p className="text-xs text-muted-foreground">
          Left:{" "}
          {card.remaining_spells.length
            ? card.remaining_spells.map((s) => `${s.count} ${s.unit}`).join(", ")
            : "no spells"}
          ; heroes: {card.remaining_heroes.join(", ") || "none"}.
        </p>
        {card.validator_errors.map((e, i) => (
          <p key={i} className="text-xs text-danger">
            {e.text}
          </p>
        ))}
      </div>
    );
  }
  if (event.type === "needs_human") {
    const unresolved = (d.unresolved as string[] | undefined) ?? [];
    return (
      <div className="space-y-2">
        <p>{event.text}</p>
        <ul className="list-disc space-y-1 pl-5 text-muted-foreground">
          {unresolved.map((u, i) => (
            <li key={i}>{u}</li>
          ))}
        </ul>
      </div>
    );
  }
  return (
    <div>
      <p className={event.type === "error" ? "text-danger" : ""}>{event.text}</p>
      <ChangeChips changes={changes} />
    </div>
  );
}

/** Steps a model takes: each one gives a short plain-English reason, as a field it fills in (not hidden thinking). */
const MODEL_STEPS = ["plan", "verdict", "ranking", "script"];

function Rationale({ event }: { event: AgentEvent }) {
  if (!MODEL_STEPS.includes(event.type)) return null;
  const d = event.data as { rationale?: string; plan?: { rationale?: string } };
  const text = (d.rationale ?? d.plan?.rationale ?? "").trim();
  return (
    <p className="mt-2 border-t border-border pt-2 text-xs text-muted-foreground">
      <span className="font-medium text-foreground">Why: </span>
      {text || "the agent gave no reason for this step."}
    </p>
  );
}

interface Props {
  events: AgentEvent[];
  changes: Map<number, Change[]>;
  run: Run | null;
  replay: boolean;
  onDecide: (decision: "accept" | "reject") => void;
  deciding: boolean;
}

export function DebateFeed({ events, changes, run, replay, onDecide, deciding }: Props) {
  const bottom = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    bottom.current?.scrollIntoView({ block: "end", behavior: calm ? "auto" : "smooth" });
  }, [events.length]);
  const lastHuman = [...events].reverse().find((e) => e.type === "needs_human");

  return (
    <Card className="flex h-full min-h-96 flex-col">
      <CardHeader className="pb-2">
        <CardTitle className="flex items-center justify-between text-base">
          Debate
          {replay && <Badge variant="outline">Replay</Badge>}
        </CardTitle>
      </CardHeader>
      <CardContent className="min-h-0 flex-1">
        {events.length === 0 ? (
          <p className="py-12 text-center text-sm text-muted-foreground">
            No events yet. They appear here as the agents work.
          </p>
        ) : (
          <ScrollArea className="h-[60vh] pr-3">
            <ol
              className="space-y-3"
              aria-live="polite"
              aria-relevant="additions"
              aria-label="Agent events"
            >
              {events.map((event) => {
                const key = AGENT_BY_NAME[event.agent];
                const agent = key ? agentByKey(key) : null;
                const system = SYSTEM_STYLE[event.agent];
                const color = agent?.color ?? system?.color ?? "var(--text-muted)";
                const Icon = agent?.icon ?? Bot;
                const name = agent?.name ?? system?.label ?? event.agent;
                return (
                  <li
                    key={event.id}
                    className="rounded-xl border border-border bg-muted/10 p-3 text-sm"
                    style={{ borderLeft: `4px solid ${color}` }}
                  >
                    <div className="mb-1 flex items-center gap-2">
                      <Icon className="size-4" style={{ color }} aria-hidden />
                      <span className="font-medium" style={{ color }}>
                        {name}
                      </span>
                      <span className="ml-auto font-mono text-[11px] text-muted-foreground">
                        {timeOf(event.created_at)}
                      </span>
                    </div>
                    <Body event={event} changes={changes.get(event.id) ?? []} />
                    <Rationale event={event} />
                    {event.id === lastHuman?.id && run?.status === "awaiting_human" && !replay && (
                      <div className="mt-3 flex gap-2">
                        <Button size="sm" onClick={() => onDecide("accept")} disabled={deciding}>
                          <Check /> Accept as is
                        </Button>
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => onDecide("reject")}
                          disabled={deciding}
                        >
                          <X /> Reject plan
                        </Button>
                      </div>
                    )}
                  </li>
                );
              })}
            </ol>
            <div ref={bottom} />
          </ScrollArea>
        )}
      </CardContent>
    </Card>
  );
}
