// The "Type my army" form as plain data, and the rules that turn it into a TypedArmy for POST /runs/battle.
// The server checks every name against the game data again; this only keeps the form honest and helpful.
import type { ArmyOptions, TypedArmy } from "./types";

export const MAX_COUNT = 500; // same sanity bound as the server

export interface ArmyDraft {
  townHall: string; // as typed
  counts: Record<string, number>; // troop or spell name -> how many
  heroes: Record<string, number | null>; // hero name -> level (null = Unknown); absent = not in the army
  siege: string; // "" = none
}

export const emptyDraft = (): ArmyDraft => ({ townHall: "", counts: {}, heroes: {}, siege: "" });

/** The Town Hall level, or null while the field does not hold a whole number from 1 to `max`. */
export function townHallOf(draft: ArmyDraft, max = 50): number | null {
  const th = Number(draft.townHall);
  return Number.isInteger(th) && th >= 1 && th <= max ? th : null;
}

/** Add `delta` of a troop or spell (never below 0 or above MAX_COUNT). */
export function changeCount(draft: ArmyDraft, name: string, delta: number): ArmyDraft {
  const next = Math.min(MAX_COUNT, Math.max(0, (draft.counts[name] ?? 0) + delta));
  const counts = { ...draft.counts };
  if (next === 0) delete counts[name];
  else counts[name] = next;
  return { ...draft, counts };
}

export function toggleHero(draft: ArmyDraft, name: string): ArmyDraft {
  const heroes = { ...draft.heroes };
  if (name in heroes) delete heroes[name];
  else heroes[name] = null;
  return { ...draft, heroes };
}

/** The level typed for a hero: "" clears it (Unknown); anything that is not a whole number 1 or more is ignored. */
export function setHeroLevel(draft: ArmyDraft, name: string, text: string): ArmyDraft {
  const level = text.trim() === "" ? null : Number(text);
  if (level !== null && !(Number.isInteger(level) && level >= 1)) return draft;
  return { ...draft, heroes: { ...draft.heroes, [name]: level } };
}

/** Drop everything the Town Hall in `options` does not unlock (after the Town Hall changes). */
export function keepUnlocked(draft: ArmyDraft, options: ArmyOptions): ArmyDraft {
  const units = new Set([...options.troops, ...options.spells].map((u) => u.name));
  const heroes = new Set(options.heroes.map((h) => h.name));
  return {
    ...draft,
    counts: Object.fromEntries(Object.entries(draft.counts).filter(([n]) => units.has(n))),
    heroes: Object.fromEntries(Object.entries(draft.heroes).filter(([n]) => heroes.has(n))),
    siege: options.sieges.some((s) => s.name === draft.siege) ? draft.siege : "",
  };
}

/** Housing space the typed troops use, with the capacity, only when the game data knows the capacity.
 * Without a capacity nothing is shown: a guess would look like a fact. */
export function housing(
  draft: ArmyDraft,
  options: ArmyOptions,
): { used: number; capacity: number } | null {
  if (options.army_capacity === null) return null;
  const used = options.troops.reduce(
    (sum, t) => sum + (t.housing_space ?? 0) * (draft.counts[t.name] ?? 0),
    0,
  );
  return { used, capacity: options.army_capacity };
}

/** The typed army for the server, or the first thing the player still has to do. */
export function toTypedArmy(draft: ArmyDraft, options: ArmyOptions | null): TypedArmy | string {
  const th = townHallOf(draft, options?.max_town_hall);
  if (th === null || !options || options.town_hall !== th)
    return "Enter your Town Hall level to see what you can bring.";
  const pick = (list: { name: string }[]) =>
    list
      .filter((u) => draft.counts[u.name])
      .map((u) => ({ name: u.name, count: draft.counts[u.name] }));
  const troops = pick(options.troops);
  if (troops.length === 0) return "Add at least one troop.";
  return {
    town_hall: th,
    troops,
    spells: pick(options.spells),
    heroes: options.heroes
      .filter((h) => h.name in draft.heroes)
      .map((h) => ({ name: h.name, level: draft.heroes[h.name] ?? null })),
    siege_machine: draft.siege,
  };
}
