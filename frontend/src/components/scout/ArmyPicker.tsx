import { useEffect, useEffectEvent, useState } from "react";
import type { ReactNode } from "react";
import { Loader2, Minus, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, ApiError } from "@/lib/api";
import {
  changeCount,
  housing,
  keepUnlocked,
  setHeroLevel,
  toggleHero,
  townHallOf,
} from "@/lib/army";
import type { ArmyDraft } from "@/lib/army";
import type { ArmyOption, ArmyOptions } from "@/lib/types";

function Counter({
  unit,
  count,
  onChange,
}: {
  unit: ArmyOption;
  count: number;
  onChange: (delta: number) => void;
}) {
  return (
    <li className="flex items-center justify-between gap-2 py-0.5 text-sm">
      <span className={count ? "" : "text-muted-foreground"}>{unit.name}</span>
      <span className="flex items-center gap-1">
        <Button
          size="icon-xs"
          variant="ghost"
          aria-label={`One fewer ${unit.name}`}
          onClick={() => onChange(-1)}
          disabled={!count}
        >
          <Minus />
        </Button>
        <span className="w-8 text-center font-mono text-sm tabular-nums" aria-live="polite">
          {count}
        </span>
        <Button
          size="icon-xs"
          variant="ghost"
          aria-label={`One more ${unit.name}`}
          onClick={() => onChange(1)}
        >
          <Plus />
        </Button>
      </span>
    </li>
  );
}

function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <fieldset className="space-y-1">
      <legend className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
        {title}
      </legend>
      {children}
    </fieldset>
  );
}

/** "Type my army": Town Hall, then troops, siege machine, spells and heroes from what that Town Hall unlocks
 * (the server's game data, never a list kept here). */
export function ArmyPicker({
  draft,
  onChange,
  disabled,
  onOptions: reportOptions,
}: {
  draft: ArmyDraft;
  onChange: (draft: ArmyDraft) => void;
  disabled: boolean;
  onOptions?: (options: ArmyOptions) => void;
}) {
  const [options, setOptions] = useState<ArmyOptions | null>(null);
  const [state, setState] = useState<"idle" | "loading" | "error">("idle");
  const [error, setError] = useState("");
  const th = townHallOf(draft);
  // New options for a new Town Hall: drop from the army whatever that Town Hall does not unlock.
  const onOptions = useEffectEvent((o: ArmyOptions) => {
    setOptions(o);
    setState("idle");
    onChange(keepUnlocked(draft, o));
    reportOptions?.(o);
  });

  useEffect(() => {
    if (th === null) return;
    let current = true;
    setState("loading");
    const t = window.setTimeout(() => {
      api
        .armyOptions(th)
        .then((o) => {
          if (current) onOptions(o);
        })
        .catch((e: unknown) => {
          if (!current) return;
          setError(e instanceof ApiError ? e.message : "Could not load the army list. Try again.");
          setState("error");
        });
    }, 250);
    return () => {
      current = false;
      window.clearTimeout(t);
    };
  }, [th]);

  const space = options ? housing(draft, options) : null;
  const units = (list: ArmyOption[]) => (
    <ul>
      {list.map((u) => (
        <Counter
          key={u.name}
          unit={u}
          count={draft.counts[u.name] ?? 0}
          onChange={(d) => onChange(changeCount(draft, u.name, d))}
        />
      ))}
    </ul>
  );

  return (
    <div className="space-y-3">
      <div className="space-y-1">
        <Label htmlFor="army-th">Your Town Hall level</Label>
        <Input
          id="army-th"
          inputMode="numeric"
          placeholder="e.g. 13"
          value={draft.townHall}
          onChange={(e) => onChange({ ...draft, townHall: e.target.value })}
          disabled={disabled}
        />
      </div>
      {th === null && (
        <p className="text-xs text-muted-foreground">
          Enter your Town Hall to see what you can bring.
        </p>
      )}
      {th !== null && state === "loading" && (
        <p className="flex items-center gap-1 text-xs text-muted-foreground">
          <Loader2 className="size-3 animate-spin" aria-hidden /> Loading what Town Hall {th}{" "}
          unlocks…
        </p>
      )}
      {state === "error" && (
        <p role="alert" className="text-xs text-danger">
          {error}
        </p>
      )}
      {options && th === options.town_hall && state !== "error" && (
        <div className="max-h-80 space-y-3 overflow-y-auto pr-1">
          <Group title="Troops">{units(options.troops)}</Group>
          {options.sieges.length > 0 && (
            <Group title="Siege machine">
              <select
                aria-label="Siege machine"
                className="w-full rounded-lg border border-border bg-surface px-2 py-1 text-sm"
                value={draft.siege}
                onChange={(e) => onChange({ ...draft, siege: e.target.value })}
              >
                <option value="">None</option>
                {options.sieges.map((s) => (
                  <option key={s.name}>{s.name}</option>
                ))}
              </select>
            </Group>
          )}
          <Group title="Spells">{units(options.spells)}</Group>
          {options.heroes.length > 0 && (
            <Group title="Heroes">
              {options.heroes.map((h) => (
                <div key={h.name} className="flex items-center justify-between gap-2 text-sm">
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={h.name in draft.heroes}
                      onChange={() => onChange(toggleHero(draft, h.name))}
                    />
                    {h.name}
                  </label>
                  {h.name in draft.heroes && (
                    <Input
                      aria-label={`${h.name} level (optional)`}
                      className="h-7 w-24"
                      inputMode="numeric"
                      placeholder={h.max_level ? `1-${h.max_level}` : "Level"}
                      value={draft.heroes[h.name] ?? ""}
                      onChange={(e) => onChange(setHeroLevel(draft, h.name, e.target.value))}
                    />
                  )}
                </div>
              ))}
            </Group>
          )}
          {space ? (
            <p className="font-mono text-xs text-muted-foreground">
              Housing space used: {space.used} of {space.capacity}
            </p>
          ) : (
            options.notes.map((n) => (
              <p key={n} className="text-xs text-muted-foreground">
                {n}
              </p>
            ))
          )}
        </div>
      )}
    </div>
  );
}
