import { describe, expect, it } from "vitest";
import {
  changeCount,
  emptyDraft,
  housing,
  keepUnlocked,
  MAX_COUNT,
  setHeroLevel,
  toggleHero,
  toTypedArmy,
  townHallOf,
} from "./army";
import type { ArmyOptions } from "./types";

const options: ArmyOptions = {
  town_hall: 10,
  max_town_hall: 18,
  troops: [
    { name: "Giant", housing_space: 5, unlock_town_hall: 2 },
    { name: "Wizard", housing_space: 4, unlock_town_hall: 5 },
  ],
  sieges: [],
  spells: [{ name: "Lightning Spell", housing_space: 1, unlock_town_hall: 5 }],
  heroes: [{ name: "Barbarian King", max_level: 40 }],
  army_capacity: null,
  spell_capacity: null,
  notes: [],
};

describe("typed army form", () => {
  it("reads the Town Hall only as a whole number in range", () => {
    expect(townHallOf({ ...emptyDraft(), townHall: "13" })).toBe(13);
    expect(townHallOf({ ...emptyDraft(), townHall: "13.5" })).toBeNull();
    expect(townHallOf({ ...emptyDraft(), townHall: "20" }, 18)).toBeNull();
    expect(townHallOf(emptyDraft())).toBeNull();
  });

  it("counts never go below zero or above the bound, and zero removes the unit", () => {
    let d = changeCount(emptyDraft(), "Giant", 2);
    expect(d.counts).toEqual({ Giant: 2 });
    d = changeCount(d, "Giant", -5);
    expect(d.counts).toEqual({});
    expect(changeCount(emptyDraft(), "Giant", MAX_COUNT + 9).counts.Giant).toBe(MAX_COUNT);
  });

  it("a hero level is optional and only a whole number counts", () => {
    let d = toggleHero(emptyDraft(), "Barbarian King");
    expect(d.heroes).toEqual({ "Barbarian King": null }); // in the army, level Unknown
    d = setHeroLevel(d, "Barbarian King", "35");
    expect(d.heroes["Barbarian King"]).toBe(35);
    expect(setHeroLevel(d, "Barbarian King", "abc").heroes["Barbarian King"]).toBe(35);
    expect(setHeroLevel(d, "Barbarian King", "").heroes["Barbarian King"]).toBeNull();
    expect(toggleHero(d, "Barbarian King").heroes).toEqual({});
  });

  it("drops what a new Town Hall does not unlock", () => {
    const d = {
      ...emptyDraft(),
      counts: { Giant: 3, Yeti: 2 },
      heroes: { "Royal Champion": null },
      siege: "Wall Wrecker",
    };
    expect(keepUnlocked(d, options)).toMatchObject({ counts: { Giant: 3 }, heroes: {}, siege: "" });
  });

  it("shows housing space only when the game data has a capacity", () => {
    const d = changeCount(changeCount(emptyDraft(), "Giant", 4), "Wizard", 5);
    expect(housing(d, options)).toBeNull(); // capacity Unknown: nothing to compare against
    expect(housing(d, { ...options, army_capacity: 240 })).toEqual({ used: 40, capacity: 240 });
  });

  it("builds the army for the server, or says what is still missing", () => {
    const d = { ...emptyDraft(), townHall: "10" };
    expect(toTypedArmy(emptyDraft(), options)).toMatch(/Town Hall/);
    expect(toTypedArmy({ ...d, townHall: "11" }, options)).toMatch(/Town Hall/); // options are for another level
    expect(toTypedArmy(d, options)).toBe("Add at least one troop.");
    const full = setHeroLevel(
      toggleHero(changeCount(changeCount(d, "Giant", 8), "Lightning Spell", 3), "Barbarian King"),
      "Barbarian King",
      "30",
    );
    expect(toTypedArmy(full, options)).toEqual({
      town_hall: 10,
      troops: [{ name: "Giant", count: 8 }],
      spells: [{ name: "Lightning Spell", count: 3 }],
      heroes: [{ name: "Barbarian King", level: 30 }],
      siege_machine: "",
    });
  });
});
