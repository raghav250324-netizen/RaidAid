import { useState } from "react";
import { ChevronDown } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import type { Run } from "@/lib/types";

const SEVERITY = {
  high: "text-danger border-danger",
  medium: "text-warning border-warning",
  low: "text-muted-foreground border-border",
} as const;

/** How the council decided: each round of the script, the objections raised, and what changed because of them. */
export function CouncilPanel({ run }: { run: Run }) {
  const [open, setOpen] = useState(false);
  const rounds = run.script_rounds ?? [];
  return (
    <section className="rounded-xl border border-border bg-surface">
      <button
        type="button"
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        className="flex w-full items-center justify-between rounded-xl px-3 py-2 text-left text-sm font-medium outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        How the council decided
        <ChevronDown
          className={`size-4 transition-transform duration-[var(--dur)] ease-out ${open ? "rotate-180" : ""}`}
          aria-hidden
        />
      </button>
      {open && (
        <div className="space-y-3 border-t border-border px-3 py-3 text-sm">
          {rounds.length === 0 ? (
            <p className="text-muted-foreground">No script review has been recorded yet.</p>
          ) : (
            rounds.map((r) => (
              <div key={r.round} className="space-y-1">
                <p className="font-medium">
                  Round {r.round}{" "}
                  <span className="font-normal text-muted-foreground">
                    · Critic verdict: {r.verdict ?? "Unknown"}
                  </span>
                </p>
                {r.changed_fields.length > 0 && (
                  <p className="text-xs text-muted-foreground">
                    Changed because of the previous round:{" "}
                    <span className="font-mono">{r.changed_fields.join(", ")}</span>
                  </p>
                )}
                {r.errors.map((e, i) => (
                  <p key={i} className="text-xs text-danger">
                    <span className="font-mono">{e.field}</span> {e.text}
                  </p>
                ))}
                {r.objections.map((o) => (
                  <p key={o.id} className="flex items-start gap-2 text-xs">
                    <Badge variant="outline" className={SEVERITY[o.severity]}>
                      {o.severity}
                    </Badge>
                    <span>
                      <span className="font-mono text-muted-foreground">{o.target_field}</span>{" "}
                      {o.text}
                    </span>
                  </p>
                ))}
                {r.errors.length === 0 && r.objections.length === 0 && (
                  <p className="text-xs text-muted-foreground">Nothing raised.</p>
                )}
              </div>
            ))
          )}
          {(run.script_warnings ?? []).map((w, i) => (
            <p key={i} className="text-xs text-muted-foreground">
              Unknown: {w}
            </p>
          ))}
          <p className="text-xs text-muted-foreground">
            The plan itself was debated in the{" "}
            <a className="text-foreground underline" href={`/war-room/${run.id}`}>
              War Room
            </a>
            .
          </p>
        </div>
      )}
    </section>
  );
}
