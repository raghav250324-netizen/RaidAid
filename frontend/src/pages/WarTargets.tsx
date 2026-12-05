import { useState } from "react";
import { AlertCircle, AlertTriangle, Loader2, Target } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { api, ApiError } from "@/lib/api";
import type { WarTargets as Targets } from "@/lib/types";

const TAG_PATTERN = /^#?[0289PYLQGRJCUV]{3,}$/i;

export default function WarTargets() {
  const [tag, setTag] = useState("");
  const [data, setData] = useState<Targets | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const load = async () => {
    if (!TAG_PATTERN.test(tag.trim())) return setError("Enter your clan tag, for example #2PP.");
    setError(null);
    setLoading(true);
    try {
      setData(await api.warTargets(tag.trim()));
    } catch (e) {
      setData(null);
      setError(e instanceof ApiError ? e.message : "Something went wrong. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6 p-6">
      <header className="space-y-1">
        <h1 className="font-title text-[length:var(--text-title)] leading-tight">War targets</h1>
        <p className="text-sm text-muted-foreground">
          Suggested attack targets for your clan's current war. The code scores every match; the
          Critic flags the weak ones.
        </p>
      </header>
      <form
        className="flex flex-wrap items-end gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          void load();
        }}
      >
        <div className="space-y-2">
          <Label htmlFor="clan">Clan tag</Label>
          <Input
            id="clan"
            placeholder="#2PP"
            value={tag}
            onChange={(e) => setTag(e.target.value)}
            disabled={loading}
          />
        </div>
        <Button type="submit" disabled={loading}>
          {loading ? (
            <>
              <Loader2 className="animate-spin" /> Reading the war…
            </>
          ) : (
            <>
              <Target /> Suggest targets
            </>
          )}
        </Button>
      </form>

      {error && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-xl border border-destructive/50 bg-destructive/10 p-3 text-sm"
        >
          <AlertCircle className="mt-0.5 size-4 shrink-0 text-destructive" aria-hidden /> {error}
        </div>
      )}
      {loading && (
        <div className="space-y-2">
          <Skeleton className="h-8" />
          <Skeleton className="h-8" />
          <Skeleton className="h-8" />
        </div>
      )}
      {!loading && !data && !error && (
        <p className="text-sm text-muted-foreground">
          Nothing yet. Enter a clan tag while the clan is in a war.
        </p>
      )}

      {data && !loading && (
        <Card>
          <CardContent className="space-y-4 p-4">
            <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
              <Badge variant="outline">
                {data.war.is_cwl ? "Clan War League" : "Regular war"} · {data.war.state}
              </Badge>
              <span>
                {data.war.team_size} v {data.war.team_size}
              </span>
              <span>
                · profiles: {data.profiles.fetched} fetched, {data.profiles.cached} cached,{" "}
                {data.profiles.unknown} Unknown
              </span>
              {data.critic.status !== "ok" && (
                <Badge variant="outline" className="border-warning text-warning">
                  Critic {data.critic.status}
                  {data.critic.reason ? `: ${data.critic.reason}` : ""}
                </Badge>
              )}
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-left text-xs text-muted-foreground">
                    <th className="py-2 pr-3 font-normal">Enemy base</th>
                    <th className="pr-3 font-normal">Suggested attacker</th>
                    <th className="pr-3 text-right font-normal">Score</th>
                    <th className="font-normal">Why</th>
                  </tr>
                </thead>
                <tbody>
                  {data.assignments.map((a) => (
                    <tr key={a.enemy.tag} className="border-t border-border align-top">
                      <td className="py-2 pr-3">
                        <span className="font-mono">#{a.enemy.map_position}</span> TH
                        {a.enemy.town_hall}
                        <div className="text-xs text-muted-foreground">{a.enemy.name}</div>
                      </td>
                      <td className="pr-3">
                        {a.member.name}
                        <div className="text-xs text-muted-foreground">
                          TH{a.member.town_hall} · war #{a.member.map_position}
                        </div>
                      </td>
                      <td className="pr-3 text-right font-mono">{a.score}</td>
                      <td className="space-y-1 py-2">
                        <p>{a.reason}</p>
                        {a.weak && (
                          <p className="flex items-center gap-1 text-xs text-warning">
                            <AlertTriangle className="size-3.5" aria-hidden /> Weak match (code
                            rule).
                          </p>
                        )}
                        {a.critic_flag && (
                          <p
                            className="flex items-center gap-1 text-xs"
                            style={{ color: "var(--agent-critic)" }}
                          >
                            <AlertTriangle className="size-3.5" aria-hidden /> Critic:{" "}
                            {a.critic_flag}
                          </p>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {data.assignments.length === 0 && (
              <p className="text-sm text-muted-foreground">No assignments could be made.</p>
            )}
            {data.unassigned.length > 0 && (
              <ul className="space-y-1 text-xs text-warning">
                {data.unassigned.map((u) => (
                  <li key={u.member.tag}>
                    {u.member.name} (TH{u.member.town_hall}): {u.reason}
                  </li>
                ))}
              </ul>
            )}
            <ul className="space-y-1 text-xs text-muted-foreground">
              {Object.values(data.rules).map((r, i) => (
                <li key={i}>{r}</li>
              ))}
            </ul>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
