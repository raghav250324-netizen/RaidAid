"""Shared shapes for the council: the Plan the Battle Strategist writes, the objections and verdict the Critic / Chief Reviewer returns,
and the state that moves between graph nodes. Keeping them in one place means agents and code checks agree on every field name."""
from typing import Literal, TypedDict

from pydantic import BaseModel, Field


class UnitCount(BaseModel):
    unit: str
    count: int


class Target(BaseModel):
    box_id: str  # id of a defense on the confirmed scout map
    note: str


class SpellPlacement(BaseModel):
    spell: str
    box_id: str
    note: str


class HeroTiming(BaseModel):
    hero: str
    ability_second: int
    note: str


class Step(BaseModel):
    second: int
    text: str
    box_id: str = ""  # empty = not tied to one defense


class ObjectionAnswer(BaseModel):
    objection_id: str
    answer: str


class Plan(BaseModel):
    army: list[UnitCount]
    spells: list[UnitCount]
    siege_machine: str  # empty string = none
    clan_castle_request: list[UnitCount]
    entry_side: Literal["12", "3", "6", "9"]
    funnel_targets: list[Target]
    spell_placements: list[SpellPlacement]
    hero_timing: list[HeroTiming]
    steps: list[Step]
    answers: list[ObjectionAnswer]  # on a revision: one answer per objection id; first draft: empty
    rationale: str = ""  # one or two plain-English sentences saying why; shown to the player (reasons, not hidden thinking)


class Objection(BaseModel):
    id: str  # replaced by code with a unique id
    severity: Literal["high", "medium", "low"]
    text: str
    target_field: str  # a Plan field name, e.g. "entry_side"


class Critique(BaseModel):
    objections: list[Objection]
    verdict: Literal["approve", "revise", "needs_human"]
    rationale: str = ""  # one or two plain-English sentences saying why; shown to the player (reasons, not hidden thinking)


class Briefing(BaseModel):
    lines: list[str] = Field(min_length=5, max_length=5)


class Lesson(BaseModel):
    text: str  # one line


class RankedItem(BaseModel):
    key: str  # a candidate key, e.g. "hero:Barbarian King"
    reason: str  # one line


class VillageRanking(BaseModel):
    ranking: list[RankedItem]  # best first
    answers: list[ObjectionAnswer]  # on a revision: one answer per objection id; first draft: empty
    rationale: str = ""  # one or two plain-English sentences saying why; shown to the player (reasons, not hidden thinking)


class ConflictNote(BaseModel):
    conflict_id: str
    explanation: str
    change: Literal["battle_plan", "village_plan"]  # which plan should change
    suggestion: str


class ConflictNotes(BaseModel):
    notes: list[ConflictNote]


class RunState(TypedDict, total=False):
    run_id: str
    scout_map: dict
    village: dict
    strategies: str
    lessons: list[str]
    plan: dict
    round: int  # 0 = first draft; each revision adds 1
    validator_errors: list[dict]
    warnings: list[str]
    objections: list[dict]
    unanswered: list[str]  # objection ids the Strategist has not answered yet
    verdict: str
    rationale: str  # the last model step's plain-English reason
    human: dict  # the human's answer: {"decision": "accept" | "reject", "note": str}
    briefing: list[str]
    live_calls: int  # model calls that were not replayed



class VillageRunState(TypedDict, total=False):
    run_id: str
    village: dict
    rules: dict
    war_windows: list[dict]
    lessons: list[str]
    now: str  # ISO time the run started; every round schedules from the same moment
    answers: list[dict]  # the Optimizer's answers to the previous objections
    candidates: list[dict]
    battle_plan: dict | None  # latest finished battle plan for the same player, if any
    ranking: list[dict]  # [{key, reason}] best first
    schedule: dict
    round: int
    validator_errors: list[dict]
    warnings: list[str]
    objections: list[dict]
    verdict: str
    rationale: str
    unanswered: list[str]
    human: dict
    conflicts: list[dict]
    conflict_notes: list[dict]
    constraints: dict  # {"pin": [keys], "veto": [keys]} set by the player on the upgrade timeline
    live_calls: int



