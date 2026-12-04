import { ArrowRight, ShieldAlert } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { Risk, Run } from "@/lib/types";

const LEVEL_COLOR: Record<Risk["level"], string> = {
  Low: "var(--success)",
  Medium: "var(--warning)",
  High: "var(--danger)",
};

/** Heuristic risk of the current plan. After a what-if (override) it also shows before -> after for each factor. */
export function RiskCard({ run }: { run: Run | null }) {
  const risk = run?.risk;
  const before = run?.risk_before;
  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="flex items-center justify-between gap-2 text-base">
          <span className="flex items-center gap-2">
            <ShieldAlert className="size-4" aria-hidden /> Risk
          </span>
          {risk && (
            <span className="flex items-center gap-2">
              {before && (
                <>
                  <span className="text-sm" style={{ color: LEVEL_COLOR[before.level] }}>
                    {before.level}
                  </span>
                  <ArrowRight className="size-3.5 text-muted-foreground" aria-label="changed to" />
                </>
              )}
              <Badge
                variant="outline"
                style={{ color: LEVEL_COLOR[risk.level], borderColor: LEVEL_COLOR[risk.level] }}
              >
                {risk.level} · {risk.points}/{risk.max_points}
              </Badge>
            </span>
          )}
        </CardTitle>
        <p className="text-xs text-muted-foreground">
          {risk?.disclaimer ?? "Heuristic score, not a win probability"}
        </p>
      </CardHeader>
      <CardContent>
        {!risk ? (
          <p className="text-sm text-muted-foreground">
            The risk is computed once the Critic has reviewed a plan.
          </p>
        ) : (
          <>
            {run?.what_if && before && (
              <p className="mb-2 text-xs text-muted-foreground">
                What-if: you changed{" "}
                <span className="font-mono text-foreground">{run.what_if.field}</span>. Before →
                after:
              </p>
            )}
            <ul className="space-y-2 text-sm">
              {risk.factors.map((f) => {
                const old = before?.factors.find((b) => b.id === f.id);
                const changed = old && (old.points !== f.points || old.value !== f.value);
                return (
                  <li
                    key={f.id}
                    className={`rounded-lg border p-2 ${changed ? "border-primary/60" : "border-border"}`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span>{f.label}</span>
                      <span className="flex items-center gap-1 font-mono text-xs">
                        {changed && (
                          <>
                            <span className="text-muted-foreground">
                              {old.value} ({old.points})
                            </span>
                            <ArrowRight className="size-3" aria-label="changed to" />
                          </>
                        )}
                        <span>
                          {f.value} ({f.points}/{f.max}){f.unknown ? " · Unknown" : ""}
                        </span>
                      </span>
                    </div>
                    <p className="mt-1 text-xs text-muted-foreground">{f.detail}</p>
                    <p className="text-[11px] text-muted-foreground/80">Rule: {f.rule}</p>
                  </li>
                );
              })}
            </ul>
            <p className="mt-2 text-[11px] text-muted-foreground">
              Bands:{" "}
              {Object.entries(risk.bands)
                .map(([k, v]) => `${k} ${v}`)
                .join(" · ")}{" "}
              points. Unknown counts as 1.
            </p>
          </>
        )}
      </CardContent>
    </Card>
  );
}
