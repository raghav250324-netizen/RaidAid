import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { AlertCircle, CheckCircle2, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { api, ApiError } from "@/lib/api";

const TAG_PATTERN = /^#?[0289PYLQGRJCUV]{3,}$/i;
const message = (e: unknown) =>
  e instanceof ApiError ? e.message : "Something went wrong. Please try again.";

/** Starts a village run. The export gives builders, lab and timers; typed loot fills in what the export does not have. */
export default function Village() {
  const navigate = useNavigate();
  const [player, setPlayer] = useState("");
  const [clan, setClan] = useState("");
  const [exportText, setExportText] = useState("");
  const [imported, setImported] = useState<string | null>(null);
  const [loot, setLoot] = useState({ gold: "", elixir: "", dark_elixir: "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const num = (v: string) => (v.trim() === "" ? null : Number(v.replace(/[, ]/g, "")));
  const lootOk = Object.values(loot).every((v) => {
    const n = num(v);
    return n === null || (Number.isInteger(n) && n >= 0);
  });

  const doImport = async () => {
    setError(null);
    setImported(null);
    if (!exportText.trim()) return setError("Paste the village export first.");
    setBusy(true);
    try {
      const r = await api.importVillage(exportText);
      const unknown = r.unknown.length
        ? ` Unknown: ${r.unknown.join(", ").replaceAll("_", " ")}.`
        : "";
      setImported(
        `Loaded ${r.player_tag}: Town Hall ${r.town_hall}, ${r.builders ?? "Unknown"} builders, ${r.heroes} heroes, laboratory ${r.lab_idle ? "idle" : "busy"}.${unknown}`,
      );
      if (!player) setPlayer(r.player_tag);
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  };

  const start = async () => {
    if (!TAG_PATTERN.test(player.trim()))
      return setError("Enter your player tag, for example #2PP.");
    if (!TAG_PATTERN.test(clan.trim())) return setError("Enter your clan tag, for example #2PP.");
    if (!lootOk)
      return setError(
        "Loot amounts must be whole numbers, 0 or more. Leave a box empty if you do not know it.",
      );
    setError(null);
    setBusy(true);
    try {
      const { run_id } = await api.startVillage(player.trim(), clan.trim(), {
        gold: num(loot.gold),
        elixir: num(loot.elixir),
        dark_elixir: num(loot.dark_elixir),
      });
      void navigate(`/war-room/${run_id}`);
    } catch (e) {
      setError(message(e));
      setBusy(false);
    }
  };

  return (
    <div className="max-w-2xl space-y-6 p-6">
      <header className="space-y-1">
        <h1 className="font-title text-[length:var(--text-title)] leading-tight">Village</h1>
        <p className="text-sm text-muted-foreground">
          The Village Optimizer ranks your upgrades. Code schedules them around the clan's current
          war, and the Critic checks the result before you see it.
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

      <section className="space-y-2">
        <Label htmlFor="export">Village export (optional, recommended)</Label>
        <Textarea
          id="export"
          className="min-h-28 font-mono text-xs"
          placeholder='Paste the JSON from the in-game village export: it starts with { and has a "buildings" list.'
          value={exportText}
          onChange={(e) => setExportText(e.target.value)}
          disabled={busy}
        />
        <div className="flex items-center gap-3">
          <Button variant="secondary" onClick={() => void doImport()} disabled={busy}>
            Load export
          </Button>
          {imported && (
            <p className="flex items-center gap-1 text-sm text-success">
              <CheckCircle2 className="size-4" aria-hidden /> {imported}
            </p>
          )}
        </div>
        <p className="text-xs text-muted-foreground">
          Without it, builders, laboratory status, building levels and resources are Unknown and the
          plan says so.
        </p>
      </section>

      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          void start();
        }}
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="space-y-2">
            <Label htmlFor="player">Your player tag</Label>
            <Input
              id="player"
              placeholder="#2PP"
              value={player}
              onChange={(e) => setPlayer(e.target.value)}
              disabled={busy}
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="clan">Your clan tag</Label>
            <Input
              id="clan"
              placeholder="#2PP"
              value={clan}
              onChange={(e) => setClan(e.target.value)}
              disabled={busy}
            />
          </div>
        </div>
        <fieldset className="space-y-2">
          <legend className="text-sm">Current loot (only used if the export has no amounts)</legend>
          <div className="grid gap-4 sm:grid-cols-3">
            {(
              [
                ["gold", "Gold"],
                ["elixir", "Elixir"],
                ["dark_elixir", "Dark Elixir"],
              ] as const
            ).map(([k, label]) => (
              <div key={k} className="space-y-1">
                <Label htmlFor={k} className="text-xs">
                  {label}
                </Label>
                <Input
                  id={k}
                  inputMode="numeric"
                  placeholder="Unknown"
                  value={loot[k]}
                  onChange={(e) => setLoot({ ...loot, [k]: e.target.value })}
                  disabled={busy}
                />
              </div>
            ))}
          </div>
        </fieldset>
        <Button type="submit" disabled={busy}>
          {busy ? (
            <>
              <Loader2 className="animate-spin" /> Working…
            </>
          ) : (
            "Plan my upgrades"
          )}
        </Button>
      </form>
    </div>
  );
}
