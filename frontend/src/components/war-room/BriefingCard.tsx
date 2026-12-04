import { Gavel } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { Run } from "@/lib/types";

export function BriefingCard({ run }: { run: Run | null }) {
  const lines = run?.briefing;
  return (
    <Card style={{ borderTop: "3px solid #FF8A6B" }}>
      <CardHeader className="pb-2">
        <CardTitle className="flex items-center justify-between gap-2 text-base">
          <span className="flex items-center gap-2" style={{ color: "#FF8A6B" }}>
            <Gavel className="size-4" aria-hidden /> Critic briefing
          </span>
          {run?.status === "accepted_with_issues" && <Badge variant="outline" className="border-[#F5B544] text-[#F5B544]">Accepted with issues</Badge>}
          {run?.status === "approved" && <Badge variant="outline" className="border-[#3DD68C] text-[#3DD68C]">Approved</Badge>}
          {run?.replayed && <Badge variant="outline">Replay</Badge>}
        </CardTitle>
      </CardHeader>
      <CardContent>
        {run?.status === "failed" ? (
          <p className="text-sm text-[#FF5C6C]">{run.error ?? "The run failed."}</p>
        ) : run?.status === "rejected" ? (
          <p className="text-sm text-muted-foreground">You rejected this plan, so there is no briefing.</p>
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
          <p className="text-sm text-muted-foreground">The briefing is written once the plan is approved.</p>
        )}
      </CardContent>
    </Card>
  );
}
