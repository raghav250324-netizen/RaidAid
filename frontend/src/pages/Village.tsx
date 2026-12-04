import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { AlertCircle, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, ApiError } from "@/lib/api";

const TAG_PATTERN = /^#?[0289PYLQGRJCUV]{3,}$/i;

/** Starts a village run: the Village Optimizer ranks upgrades and the scheduler places them around the clan's current war. */
export default function Village() {
  const navigate = useNavigate();
  const [player, setPlayer] = useState("");
  const [clan, setClan] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const start = async () => {
    if (!TAG_PATTERN.test(player.trim())) return setError("Enter your player tag, for example #2PP.");
    if (!TAG_PATTERN.test(clan.trim())) return setError("Enter your clan tag, for example #2PP.");
    setError(null);
    setBusy(true);
    try {
      const { run_id } = await api.startVillage(player.trim(), clan.trim());
      navigate(`/war-room/${run_id}`);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Something went wrong. Please try again.");
      setBusy(false);
    }
  };

  return (
    <div className="max-w-xl space-y-6 p-6">
      <header className="space-y-1">
        <h1 className="font-title text-[length:var(--text-title)] leading-tight">Village</h1>
        <p className="text-sm text-muted-foreground">The Village Optimizer ranks your upgrades. Code schedules them around the clan's current war, and the Critic checks the result.</p>
      </header>
      {error && <div role="alert" className="flex items-start gap-2 rounded-xl border border-danger/50 bg-danger/10 p-3 text-sm"><AlertCircle className="mt-0.5 size-4 shrink-0 text-danger" aria-hidden /> {error}</div>}
      <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); start(); }}>
        <div className="space-y-2">
          <Label htmlFor="player">Your player tag</Label>
          <Input id="player" placeholder="#2PP" value={player} onChange={(e) => setPlayer(e.target.value)} disabled={busy} />
        </div>
        <div className="space-y-2">
          <Label htmlFor="clan">Your clan tag</Label>
          <Input id="clan" placeholder="#2PP" value={clan} onChange={(e) => setClan(e.target.value)} disabled={busy} />
        </div>
        <Button type="submit" disabled={busy}>{busy ? <><Loader2 className="animate-spin" /> Starting…</> : "Plan my upgrades"}</Button>
      </form>
    </div>
  );
}
