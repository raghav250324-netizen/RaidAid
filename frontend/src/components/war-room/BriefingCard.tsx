import { Gavel } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { Run } from "@/lib/types";

export function BriefingCard({ run }: { run: Run | null }) {
  if (run?.kind === "village") return null; // a village run has its own progression briefing, in the Village tab
  const lines = run?.briefing;
  return (
    <Card style={{ borderTop: "3px solid var(--agent-critic)" }}>
      <CardHeader className="pb-2">
        <CardTitle className="flex items-center justify-between gap-2 text-base">
          <span className="flex items-center gap-2" style={{ color: "var(--agent-critic)" }}>
            <Gavel className="size-4" aria-hidden /> Critic briefing
          </span>
          {run?.status === "accepted_with_issues" && (
            <Badge variant="outline" className="border-warning text-warning">
              Accepted with issues
            </Badge>
          )}
          {run?.status === "approved" && (
            <Badge variant="outline" className="border-success text-success">
              Approved
            </Badge>
          )}
          {run?.replayed && <Badge variant="outline">Replay</Badge>}
        </CardTitle>
      </CardHeader>
      <CardContent>
        {run?.status === "failed" ? (
          <p className="text-sm text-danger">{run.error ?? "The run failed."}</p>
        ) : run?.status === "rejected" ? (
          <p className="text-sm text-muted-foreground">
            You rejected this plan, so there is no briefing.
          </p>
        ) : lines && lines.length > 0 ? (
          <ol className="space-y-2 text-sm">
            {lines.map((line, i) => (
              <li key={i} className="flex gap-3">
                <span className="font-mono text-muted-foreground">{i + 1}</span>
                <span>{line}</span>
              </li>
            ))}
          </ol>
        ) : (
          <p className="text-sm text-muted-foreground">
            The briefing is written once the plan is approved.
          </p>
        )}
      </CardContent>
    </Card>
  );
}
