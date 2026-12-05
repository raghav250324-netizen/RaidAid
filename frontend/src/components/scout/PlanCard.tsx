import { useState } from "react";
import { AlertCircle, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { CallsLeft } from "@/components/CallsLeft";
import { ArmyPicker } from "@/components/scout/ArmyPicker";
import { useUsage } from "@/hooks/useUsage";
import { emptyDraft, toTypedArmy } from "@/lib/army";
import type { ArmyDraft } from "@/lib/army";
import type { ArmyOptions, Attacker } from "@/lib/types";

const TAG_PATTERN = /^#?[0289PYLQGRJCUV]{3,}$/i; // characters allowed in Clash of Clans tags

type Mode = "tag" | "army";

/** The last step of the Scout Review: who attacks (a player tag, or an army typed here), then "Plan the attack".
 * `onStart` resolves to an error message, or null once the council has started. */
export function PlanCard({
  roast,
  roasted,
  starting,
  canStart,
  onStart,
  onReset,
}: {
  roast: boolean;
  roasted: boolean;
  starting: boolean;
  canStart: boolean;
  onStart: (attacker: Attacker) => Promise<string | null>;
  onReset: () => void;
}) {
  const [mode, setMode] = useState<Mode>("tag");
  const [tag, setTag] = useState("");
  const [draft, setDraft] = useState<ArmyDraft>(emptyDraft);
  // The picker loads what the typed Town Hall unlocks; the same list checks the army before it is sent.
  const [armyOptions, setArmyOptions] = useState<ArmyOptions | null>(null);
  const [error, setError] = useState<{ text: string; fromTag: boolean } | null>(null);
  const usage = useUsage(0);

  const start = async () => {
    let attacker: Attacker;
    if (mode === "tag") {
      if (!TAG_PATTERN.test(tag.trim()))
        return setError({ text: "Enter your player tag, for example #2PP.", fromTag: false });
      attacker = { player_tag: tag.trim() };
    } else {
      const army = toTypedArmy(draft, armyOptions);
      if (typeof army === "string") return setError({ text: army, fromTag: false });
      attacker = { army };
    }
    setError(null);
    const problem = await onStart(attacker);
    // A failed tag lookup (no tag, API down, login failed) offers the typed army in one click.
    if (problem) setError({ text: problem, fromTag: mode === "tag" });
  };

  const label = roast
    ? roasted
      ? "Roast again with these boxes"
      : "Roast my base"
    : "Plan the attack";
  return (
    <Card>
      <CardContent className="space-y-3 p-4">
        <div
          role="radiogroup"
          aria-label="Who attacks"
          className="grid grid-cols-2 gap-1 rounded-lg border border-border p-0.5"
        >
          {(
            [
              ["tag", "Use my player tag"],
              ["army", "Type my army"],
            ] as const
          ).map(([value, text]) => (
            <button
              key={value}
              type="button"
              role="radio"
              aria-checked={mode === value}
              onClick={() => {
                setMode(value);
                setError(null);
              }}
              className={`rounded-md px-2 py-1.5 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring ${mode === value ? "bg-raised text-foreground" : "text-muted-foreground hover:bg-raised"}`}
            >
              {text}
            </button>
          ))}
        </div>
        {mode === "tag" ? (
          <div className="space-y-2">
            <Label htmlFor="tag">Your player tag</Label>
            <Input
              id="tag"
              placeholder="#2PP"
              value={tag}
              onChange={(e) => setTag(e.target.value)}
              disabled={starting}
            />
            <p className="text-xs text-muted-foreground">
              Your troops, spells and hero levels are read from the Clash of Clans API.
            </p>
          </div>
        ) : (
          <ArmyPicker
            draft={draft}
            onChange={setDraft}
            disabled={starting}
            onOptions={setArmyOptions}
          />
        )}
        {error && (
          <div
            role="alert"
            className="space-y-2 rounded-lg border border-danger/50 bg-danger/10 p-2 text-sm"
          >
            <p className="flex items-start gap-2">
              <AlertCircle className="mt-0.5 size-4 shrink-0 text-danger" aria-hidden />{" "}
              {error.text}
            </p>
            {error.fromTag && (
              <Button
                size="sm"
                variant="secondary"
                onClick={() => {
                  setMode("army");
                  setError(null);
                }}
              >
                Type my army instead
              </Button>
            )}
          </div>
        )}
        <CallsLeft usage={usage} />
        <Button className="w-full" onClick={() => void start()} disabled={starting || !canStart}>
          {starting ? (
            <>
              <Loader2 className="animate-spin" /> Starting the council…
            </>
          ) : (
            label
          )}
        </Button>
        <Button variant="ghost" className="w-full" onClick={onReset} disabled={starting}>
          Scan a different screenshot
        </Button>
      </CardContent>
    </Card>
  );
}
