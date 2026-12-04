import { useEffect, useState } from "react";
import { Flame, Loader2, Swords } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api";
import type { DefenseMove, Run, Vulnerability } from "@/lib/types";

const LEVEL_COLOR = {
  Low: "var(--success)",
  Medium: "var(--warning)",
  High: "var(--danger)",
} as const;

/** Base Vulnerability Score: computed by code from the saved boxes, so it updates after every move. */
export function VulnerabilityCard({
  vuln,
  loading,
}: {
  vuln: Vulnerability | null;
  loading: boolean;
}) {
  return (
    <Card style={{ borderTop: "3px solid var(--agent-critic)" }}>
      <CardHeader className="pb-2">
        <CardTitle className="flex items-center justify-between gap-2 text-sm">
          <span className="flex items-center gap-2">
            <Flame className="size-4" aria-hidden /> Base Vulnerability Score
          </span>
          {loading && (
            <Loader2 className="size-4 animate-spin text-muted-foreground" aria-label="Updating" />
          )}
        </CardTitle>
        <p className="text-xs text-muted-foreground">
          {vuln?.disclaimer ?? "Heuristic score from the screenshot"}
        </p>
      </CardHeader>
      <CardContent className="space-y-3">
        {!vuln ? (
          <p className="text-sm text-muted-foreground">Scan your base to see its score.</p>
        ) : (
          <>
            <div className="flex items-baseline gap-3" aria-live="polite">
              <span className="font-mono text-4xl">
                {vuln.score === null ? "Unknown" : vuln.score.toFixed(1)}
              </span>
              {vuln.score !== null && <span className="text-sm text-muted-foreground">/ 100</span>}
              {vuln.level && (
                <Badge
                  variant="outline"
                  style={{ color: LEVEL_COLOR[vuln.level], borderColor: LEVEL_COLOR[vuln.level] }}
                >
                  {vuln.level} vulnerability
                </Badge>
              )}
            </div>
            <p className="text-xs text-muted-foreground">
              Average of the {vuln.measured_factors} factor(s) that could be measured. Higher =
              easier to attack. Bands:{" "}
              {Object.entries(vuln.bands)
                .map(([k, v]) => `${k} ${v}`)
                .join(" · ")}
              .
            </p>
            <ul className="space-y-2 text-sm">
              {vuln.factors.map((f) => (
                <li key={f.id} className="rounded-lg border border-border p-2">
                  <div className="flex items-center justify-between gap-2">
                    <span>{f.label}</span>
                    <span className="font-mono text-xs">
                      {f.unknown ? "Unknown" : `${f.value} → ${f.vulnerability}`}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-muted-foreground">{f.detail}</p>
                  <p className="text-[11px] text-muted-foreground/80">Formula: {f.formula}</p>
                </li>
              ))}
            </ul>
          </>
        )}
      </CardContent>
    </Card>
  );
}

const DONE = ["approved", "accepted_with_issues", "rejected", "failed", "awaiting_human"];

/** The strongest attack against the base (the normal battle council) and the Critic's defense moves. */
export function RoastResults({
  runId,
  moves,
  movesLoading,
  onMovesRefresh,
  onPick,
}: {
  runId: string | null;
  moves: DefenseMove[] | null;
  movesLoading: boolean;
  onMovesRefresh: () => void;
  onPick: (id: string) => void;
}) {
  const [run, setRun] = useState<Run | null>(null);
  useEffect(() => {
    if (!runId) return;
    let alive = true;
    const load = () =>
      api
        .run(runId)
        .then((r) => {
          if (alive) setRun(r);
        })
        .catch(() => {});
    load();
    const t = window.setInterval(() => {
      if (!run || !DONE.includes(run.status)) load();
    }, 2000);
    return () => {
      alive = false;
      window.clearInterval(t);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- keyed on the id or status on purpose; depending on the whole object would re-run on every edit
  }, [runId, run?.status]);

  if (!runId) return null;
  const plan = run?.plan as
    { entry_side?: string; steps?: { second: number; text: string }[] } | undefined;
  return (
    <div className="space-y-4">
      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="flex items-center justify-between gap-2 text-sm">
            <span className="flex items-center gap-2" style={{ color: "var(--agent-strategist)" }}>
              <Swords className="size-4" aria-hidden /> Strongest attack against your base
            </span>
            <Badge variant="outline" className="capitalize">
              {run ? run.status.replaceAll("_", " ") : "starting"}
            </Badge>
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-2 text-sm">
          {!plan ? (
            <p className="text-muted-foreground">
              The Battle Strategist is planning with your army…
            </p>
          ) : (
            <>
              <p>
                Enter at <span className="font-mono">{plan.entry_side} o'clock</span>.
              </p>
              <ol className="space-y-1">
                {(plan.steps ?? []).map((s, i) => (
                  <li key={i} className="flex gap-2">
                    <span className="font-mono text-muted-foreground">{s.second}s</span>
                    {s.text}
                  </li>
                ))}
              </ol>
            </>
          )}
          {run?.briefing && (
            <ul className="list-disc space-y-1 border-t border-border pt-2 pl-5 text-muted-foreground">
              {run.briefing.map((l, i) => (
                <li key={i}>{l}</li>
              ))}
            </ul>
          )}
          {run?.status === "failed" && <p className="text-danger">{run.error}</p>}
          {run && (
            <a className="text-xs text-primary underline" href={`/war-room/${run.id}`}>
              Open in the War Room
            </a>
          )}
        </CardContent>
      </Card>
      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="flex items-center justify-between gap-2 text-sm">
            <span style={{ color: "var(--agent-critic)" }}>Critic: defense moves</span>
            <Button size="sm" variant="secondary" onClick={onMovesRefresh} disabled={movesLoading}>
              {movesLoading ? "Thinking…" : "Refresh"}
            </Button>
          </CardTitle>
        </CardHeader>
        <CardContent>
          {!moves ? (
            <p className="text-sm text-muted-foreground">Suggestions appear here.</p>
          ) : moves.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              The Critic had no valid move to suggest.
            </p>
          ) : (
            <ol className="space-y-3 text-sm">
              {moves.map((m, i) => (
                <li key={i} className="space-y-1">
                  <p>{m.text}</p>
                  <p className="text-xs text-muted-foreground">{m.reason}</p>
                  <p className="flex flex-wrap gap-1">
                    {m.box_ids.map((b) => (
                      <button
                        key={b}
                        type="button"
                        onClick={() => onPick(b)}
                        className="rounded-full border border-border px-2 font-mono text-[11px] outline-none hover:bg-muted/30 focus-visible:ring-2 focus-visible:ring-ring"
                      >
                        {b}
                      </button>
                    ))}
                  </p>
                </li>
              ))}
            </ol>
          )}
          <p className="mt-3 text-xs text-muted-foreground">
            Try a move: drag the box on the screenshot and the score above updates.
          </p>
        </CardContent>
      </Card>
    </div>
  );
}
