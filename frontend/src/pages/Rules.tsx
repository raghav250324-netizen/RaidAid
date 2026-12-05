import { useEffect, useState } from "react";
import { toast } from "sonner";
import { AlertCircle, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { api, ApiError } from "@/lib/api";
import type { PlayerRules, RulesPayload } from "@/lib/types";

const MODE_TEXT: Record<string, string> = {
  offense: "Heroes, troops, spells and equipment first. Defenses last.",
  defense: "Defenses first, then heroes and the rest.",
  balanced: "Heroes, then defenses, then troops and spells.",
};
const NUMBERS = [
  "heroes_ready_hours_before_war",
  "max_calls_per_run",
  "max_tokens_per_run",
  "max_calls_per_day",
] as const;
const message = (e: unknown) =>
  e instanceof ApiError ? e.message : "Something went wrong. Please try again.";

/** The player's own rules. They are saved to knowledge/rules.json and enforced by code, not by the agents. */
export default function Rules() {
  const [payload, setPayload] = useState<RulesPayload | null>(null);
  const [form, setForm] = useState<Record<string, string>>({});
  const [mode, setMode] = useState<PlayerRules["priority_mode"]>("balanced");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const load = () =>
    api
      .rules()
      .then((p) => {
        setPayload(p);
        setMode(p.rules.priority_mode);
        setForm(Object.fromEntries(NUMBERS.map((k) => [k, String(p.rules[k])])));
        setError(null);
      })
      .catch((e) => setError(message(e)));
  useEffect(() => {
    void load();
  }, []);

  const save = async () => {
    if (!payload) return;
    const next = { priority_mode: mode } as PlayerRules;
    for (const k of NUMBERS) {
      const raw = form[k]?.replace(/[, ]/g, "") ?? "";
      const n = Number(raw);
      const [lo, hi] = payload.limits[k];
      if (raw === "" || !Number.isInteger(n) || n < lo || n > hi)
        return setError(
          `${payload.labels[k]} must be a whole number from ${lo.toLocaleString()} to ${hi.toLocaleString()}.`,
        );
      next[k] = n;
    }
    setError(null);
    setSaving(true);
    try {
      setPayload(await api.saveRules(next));
      toast.success("Rules saved. The next run uses them.");
    } catch (e) {
      setError(message(e));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="max-w-2xl space-y-6 p-6">
      <header className="space-y-1">
        <h1 className="font-title text-[length:var(--text-title)] leading-tight">Rules</h1>
        <p className="text-sm text-muted-foreground">
          Your rules are checked by code on every plan. A plan that breaks one is marked blocked,
          and a run stops when it hits a budget cap.
        </p>
      </header>
      {error && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-xl border border-danger/50 bg-danger/10 p-3 text-sm"
        >
          <AlertCircle className="mt-0.5 size-4 shrink-0 text-danger" aria-hidden /> {error}
        </div>
      )}
      {!payload ? (
        error ? (
          <Button variant="secondary" onClick={() => void load()}>
            Try again
          </Button>
        ) : (
          <div className="space-y-2">
            <Skeleton className="h-20" />
            <Skeleton className="h-10" />
            <Skeleton className="h-10" />
          </div>
        )
      ) : (
        <form
          className="space-y-6"
          onSubmit={(e) => {
            e.preventDefault();
            void save();
          }}
        >
          <fieldset className="space-y-2">
            <legend className="text-sm font-medium">Upgrade priority</legend>
            <div
              role="radiogroup"
              aria-label="Upgrade priority"
              className="grid gap-2 sm:grid-cols-3"
            >
              {payload.modes.map((m) => (
                <label
                  key={m}
                  className={`cursor-pointer rounded-xl border p-3 text-sm transition-colors duration-[var(--dur)] ease-out has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-ring ${mode === m ? "border-primary bg-raised" : "border-border hover:bg-raised"}`}
                >
                  <input
                    type="radio"
                    name="mode"
                    value={m}
                    checked={mode === m}
                    onChange={() => setMode(m as PlayerRules["priority_mode"])}
                    className="sr-only"
                  />
                  <span className="block font-medium capitalize">{m}</span>
                  <span className="mt-1 block text-xs text-muted-foreground">{MODE_TEXT[m]}</span>
                </label>
              ))}
            </div>
            <p className="text-xs text-muted-foreground">
              A custom list of item names in knowledge/village_rules.json overrides this.
            </p>
          </fieldset>

          <fieldset className="space-y-3">
            <legend className="text-sm font-medium">Limits</legend>
            <div className="grid gap-4 sm:grid-cols-2">
              {NUMBERS.map((k) => (
                <div key={k} className="space-y-1">
                  <Label htmlFor={k} className="text-xs">
                    {payload.labels[k]}
                  </Label>
                  <Input
                    id={k}
                    inputMode="numeric"
                    value={form[k] ?? ""}
                    onChange={(e) => setForm({ ...form, [k]: e.target.value })}
                  />
                  <p className="font-mono text-[11px] text-muted-foreground">
                    {payload.limits[k][0].toLocaleString()} to{" "}
                    {payload.limits[k][1].toLocaleString()}
                  </p>
                </div>
              ))}
            </div>
            <p className="text-xs text-muted-foreground">
              {payload.price_table_set
                ? "A price table is set, so the budget meter also shows an estimated cost."
                : "No price table is set in backend/.env, so only calls and tokens are shown."}
            </p>
          </fieldset>
          <Button type="submit" disabled={saving}>
            {saving ? (
              <>
                <Loader2 className="animate-spin" /> Saving…
              </>
            ) : (
              "Save rules"
            )}
          </Button>
        </form>
      )}
    </div>
  );
}
