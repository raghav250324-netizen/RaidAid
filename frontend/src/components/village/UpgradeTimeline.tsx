import { useState } from "react";
import { toast } from "sonner";
import { Loader2, Pin, PinOff, Ban, Undo2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { api, ApiError } from "@/lib/api";
import type { Run } from "@/lib/types";

const when = (iso: string) =>
  new Date(iso).toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });

/** The village plan as lanes on a time axis. The player pins or vetoes items; the Optimizer re-plans and the Critic re-checks. */
export function UpgradeTimeline({ run }: { run: Run }) {
  const schedule = run.schedule!;
  const [pin, setPin] = useState<string[]>(run.constraints?.pin ?? []);
  const [veto, setVeto] = useState<string[]>(run.constraints?.veto ?? []);
  const [busy, setBusy] = useState(false);

  const t0 = new Date(schedule.now).getTime();
  const span = new Date(schedule.horizon_end).getTime() - t0;
  const pct = (iso: string) =>
    Math.min(100, Math.max(0, ((new Date(iso).getTime() - t0) / span) * 100));
  const dirty =
    JSON.stringify([pin, veto]) !==
    JSON.stringify([run.constraints?.pin ?? [], run.constraints?.veto ?? []]);

  const toggle = (
    list: string[],
    set: (v: string[]) => void,
    other: string[],
    setOther: (v: string[]) => void,
    key: string,
  ) => {
    set(list.includes(key) ? list.filter((k) => k !== key) : [...list, key]);
    setOther(other.filter((k) => k !== key)); // an item is pinned or vetoed, not both
  };

  const replan = async () => {
    setBusy(true);
    try {
      await api.setConstraints(run.id, pin, veto);
      toast.success("Re-planning. The Critic will check the new plan.");
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Could not re-plan.");
    } finally {
      setBusy(false);
    }
  };

  const ranked = run.ranking ?? [];
  const blocked = run.status === "running";
  return (
    <div className="space-y-4">
      <div className="space-y-2" role="group" aria-label="Upgrade timeline">
        {schedule.lanes.map((lane) => (
          <div key={lane.id} className="grid grid-cols-[96px_1fr] items-center gap-2">
            <span className="truncate text-xs text-muted-foreground" title={lane.name}>
              {lane.name}
            </span>
            <div className="relative h-7 rounded-lg border border-border bg-surface">
              {schedule.war_windows.map((w, i) => (
                <span
                  key={i}
                  className="absolute inset-y-0 bg-warning/15"
                  style={{
                    left: `${pct(w.start)}%`,
                    width: `${Math.max(0, pct(w.end) - pct(w.start))}%`,
                  }}
                  title={`War: ${when(w.start)} to ${when(w.end)}`}
                />
              ))}
              {lane.idle_gaps.map((g, i) => (
                <span
                  key={i}
                  className="absolute inset-y-1 rounded border border-dashed border-border"
                  style={{
                    left: `${pct(g.start)}%`,
                    width: `${Math.max(0, pct(g.end) - pct(g.start))}%`,
                  }}
                  title={`Idle: ${g.reason}`}
                />
              ))}
              {lane.jobs.map((j) => (
                <span
                  key={`${j.key}-${j.start}`}
                  // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex -- focusable so keyboard users can read each bar
                  tabIndex={0}
                  role="img"
                  aria-label={`${j.item} ${j.from_level} to ${j.to_level}: ${when(j.start)} to ${when(j.end)}${j.cost ? `, ${j.cost.amount.toLocaleString()} ${j.cost.resource}` : ""}${j.existing ? ", already running" : ""}`}
                  className={`absolute inset-y-1 overflow-hidden whitespace-nowrap rounded px-1 outline-none focus-visible:ring-2 focus-visible:ring-ring text-[11px] leading-5 ${veto.includes(j.key) ? "bg-danger/30 line-through" : pin.includes(j.key) ? "bg-primary text-primary-foreground" : "bg-raised"} border border-border`}
                  style={{
                    left: `${pct(j.start)}%`,
                    width: `${Math.max(2, pct(j.end) - pct(j.start))}%`,
                  }}
                  title={`${j.item} ${j.from_level} to ${j.to_level}: ${when(j.start)} to ${when(j.end)}${j.cost ? `, ${j.cost.amount.toLocaleString()} ${j.cost.resource}` : ""}${j.existing ? " (already running)" : ""}`}
                >
                  {j.item}
                </span>
              ))}
            </div>
          </div>
        ))}
        <p className="flex justify-between pl-[104px] font-mono text-[11px] text-muted-foreground">
          <span>{when(schedule.now)}</span>
          <span>{when(schedule.horizon_end)}</span>
        </p>
        <p className="pl-[104px] text-xs text-muted-foreground">
          <span className="inline-block size-2 bg-warning/40 align-middle" aria-hidden /> war window
          · dashed = idle
        </p>
      </div>

      <div>
        <p className="mb-1 text-xs uppercase tracking-wide text-muted-foreground">
          Upgrade ranking, best first
        </p>
        <ol className="space-y-1">
          {ranked.map((r, i) => (
            <li
              key={r.key}
              className="flex items-start gap-2 rounded-lg px-2 py-1 text-sm hover:bg-raised"
            >
              <span className="w-5 font-mono text-muted-foreground">{i + 1}</span>
              <span
                className={`min-w-0 flex-1 ${veto.includes(r.key) ? "line-through opacity-60" : ""}`}
              >
                {r.key.split(":").slice(1).join(":")}
                <span className="block text-xs text-muted-foreground">{r.reason}</span>
              </span>
              <Button
                size="icon-sm"
                variant={pin.includes(r.key) ? "default" : "ghost"}
                aria-pressed={pin.includes(r.key)}
                aria-label={`${pin.includes(r.key) ? "Unpin" : "Pin"} ${r.key}`}
                onClick={() => toggle(pin, setPin, veto, setVeto, r.key)}
                disabled={blocked}
              >
                {pin.includes(r.key) ? <PinOff /> : <Pin />}
              </Button>
              <Button
                size="icon-sm"
                variant={veto.includes(r.key) ? "destructive" : "ghost"}
                aria-pressed={veto.includes(r.key)}
                aria-label={`${veto.includes(r.key) ? "Remove the veto on" : "Veto"} ${r.key}`}
                onClick={() => toggle(veto, setVeto, pin, setPin, r.key)}
                disabled={blocked}
              >
                <Ban />
              </Button>
            </li>
          ))}
        </ol>
        <div className="mt-2 flex items-center gap-2">
          <Button onClick={replan} disabled={busy || blocked || !dirty}>
            {busy ? (
              <>
                <Loader2 className="animate-spin" /> Sending…
              </>
            ) : (
              "Re-plan with my pins and vetoes"
            )}
          </Button>
          {dirty && (
            <Button
              variant="ghost"
              onClick={() => {
                setPin(run.constraints?.pin ?? []);
                setVeto(run.constraints?.veto ?? []);
              }}
            >
              <Undo2 /> Reset
            </Button>
          )}
        </div>
        <p className="mt-1 text-xs text-muted-foreground">
          Pinned items go first, in the order you pin them. Vetoed items are not planned. The
          Optimizer re-plans, code checks the schedule, and the Critic reviews it again.
        </p>
      </div>
    </div>
  );
}
