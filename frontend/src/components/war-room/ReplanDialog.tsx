import { useState } from "react";
import { toast } from "sonner";
import { LifeBuoy } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { api, ApiError } from "@/lib/api";
import type { Run } from "@/lib/types";

const SURPRISES: [string, string][] = [
  ["hidden_teslas", "Hidden Teslas"],
  ["tornado_trap", "Tornado trap"],
  ["clan_castle_troops", "Clan Castle troops"],
  ["hero_died_early", "Hero died early"],
  ["custom", "Something else (type it)"],
];

/** "Something went wrong": the player says what happened and what is already used; the council re-plans the rest. */
export function ReplanDialog({ run }: { run: Run | null }) {
  const [open, setOpen] = useState(false);
  const [surprise, setSurprise] = useState("hidden_teslas");
  const [custom, setCustom] = useState("");
  const [used, setUsed] = useState<Record<string, string>>({});
  const [dead, setDead] = useState("");
  const [seconds, setSeconds] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const plan = run?.plan as
    { spells?: { unit: string; count: number }[]; hero_timing?: { hero: string }[] } | undefined;
  const spells = plan?.spells ?? [];
  const heroes = plan?.hero_timing?.map((h) => h.hero) ?? [];
  const ready =
    !!run && !!plan && (run.status === "approved" || run.status === "accepted_with_issues");

  const submit = async () => {
    if (!run) return;
    const spellsUsed = spells.flatMap((s) => {
      const n = Number(used[s.unit] || 0);
      return n > 0 ? [{ unit: s.unit, count: n }] : [];
    });
    if (
      spells.some(
        (s) =>
          used[s.unit] && !(Number(used[s.unit]) >= 0 && Number.isInteger(Number(used[s.unit]))),
      )
    )
      return setError("Spell counts must be whole numbers.");
    if (seconds && !(Number.isInteger(Number(seconds)) && Number(seconds) >= 0))
      return setError("Seconds must be a whole number, 0 or more.");
    setError(null);
    setBusy(true);
    try {
      await api.replan(run.id, {
        surprise,
        custom_text: custom,
        used_so_far: {
          spells: spellsUsed,
          heroes_dead: dead ? [dead] : [],
          seconds_elapsed: seconds ? Number(seconds) : null,
        },
      });
      toast.success("Re-plan added to the feed.");
      setOpen(false);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not re-plan.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger
        render={
          <Button
            variant="secondary"
            size="sm"
            disabled={!ready}
            title={ready ? undefined : "Available once a battle plan is approved"}
          />
        }
      >
        <LifeBuoy /> Something went wrong
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Something went wrong mid-raid</DialogTitle>
          <DialogDescription>
            Tell the council what happened and what you have already used. It suggests what to do
            with the rest, and the Critic checks it.
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          <div className="space-y-2">
            <Label htmlFor="surprise">What happened</Label>
            <Select value={surprise} onValueChange={(v) => v && setSurprise(v)}>
              <SelectTrigger id="surprise" className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {SURPRISES.map(([k, l]) => (
                  <SelectItem key={k} value={k}>
                    {l}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          {surprise === "custom" && (
            <div className="space-y-2">
              <Label htmlFor="custom">Describe it</Label>
              <Input
                id="custom"
                maxLength={300}
                value={custom}
                onChange={(e) => setCustom(e.target.value)}
              />
            </div>
          )}
          {surprise === "hero_died_early" && (
            <div className="space-y-2">
              <Label htmlFor="dead">Which hero</Label>
              <Select value={dead} onValueChange={(v) => setDead(v ?? "")}>
                <SelectTrigger id="dead" className="w-full">
                  <SelectValue placeholder="Choose a hero" />
                </SelectTrigger>
                <SelectContent>
                  {heroes.map((h) => (
                    <SelectItem key={h} value={h}>
                      {h}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          )}
          <fieldset className="space-y-2">
            <legend className="text-sm">Spells already used</legend>
            {spells.length === 0 ? (
              <p className="text-xs text-muted-foreground">The plan has no spells.</p>
            ) : (
              <div className="grid grid-cols-2 gap-2">
                {spells.map((s) => (
                  <label key={s.unit} className="flex items-center justify-between gap-2 text-sm">
                    <span>
                      {s.unit}{" "}
                      <span className="text-xs text-muted-foreground">(planned {s.count})</span>
                    </span>
                    <Input
                      className="w-16"
                      inputMode="numeric"
                      placeholder="0"
                      aria-label={`${s.unit} used`}
                      value={used[s.unit] ?? ""}
                      onChange={(e) => setUsed({ ...used, [s.unit]: e.target.value })}
                    />
                  </label>
                ))}
              </div>
            )}
          </fieldset>
          <div className="space-y-2">
            <Label htmlFor="seconds">Seconds into the attack (optional)</Label>
            <Input
              id="seconds"
              inputMode="numeric"
              className="w-24"
              value={seconds}
              onChange={(e) => setSeconds(e.target.value)}
            />
          </div>
          {error && (
            <p role="alert" className="text-sm text-danger">
              {error}
            </p>
          )}
        </div>
        <DialogFooter>
          <Button onClick={() => void submit()} disabled={busy}>
            {busy ? "Re-planning…" : "Re-plan"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
