"""Mid-raid re-planner. Code works out what is left, the Strategist suggests, code validates, the Critic checks."""

import json
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

from app import llm
from app.agents.strategist import load_prompt, scout_view
from app.config import settings
from app.council.state import Critique

SURPRISES = {
    "hidden_teslas": "Hidden Teslas appeared",
    "tornado_trap": "A tornado trap went off",
    "clan_castle_troops": "Clan Castle troops came out",
    "hero_died_early": "A hero died early",
    "custom": "Something else",
}


CUSTOM_TEXT_MAX_LENGTH = 300  # "what went wrong", typed by the player
MAX_ACTIONS = 5  # a mid-raid suggestion must be short enough to act on
MAX_USED_ENTRIES = 20  # spells or heroes in one report; an army has far fewer kinds
NAME_MAX_LENGTH = 64  # a spell or hero name; each one is checked against the plan anyway
MAX_RAID_SECONDS = 600  # a raid lasts 3 minutes; this only rejects nonsense
MAX_SPELLS_USED = 1000  # per spell; the plan's own count is the real limit (checked in remaining())


class UsedSpell(BaseModel):
    unit: str = Field(max_length=NAME_MAX_LENGTH)
    count: int = Field(
        ge=0, le=MAX_SPELLS_USED
    )  # 0 reaches remaining(), which explains the problem


class UsedSoFar(BaseModel):
    spells: list[UsedSpell] = Field([], max_length=MAX_USED_ENTRIES)
    heroes_dead: list[Annotated[str, Field(max_length=NAME_MAX_LENGTH)]] = Field(
        [], max_length=MAX_USED_ENTRIES
    )
    seconds_elapsed: int | None = Field(None, ge=0, le=MAX_RAID_SECONDS)


class ReplanRequest(BaseModel):
    surprise: Literal[
        "hidden_teslas", "tornado_trap", "clan_castle_troops", "hero_died_early", "custom"
    ]
    custom_text: str = Field("", max_length=CUSTOM_TEXT_MAX_LENGTH)
    used_so_far: UsedSoFar = UsedSoFar()


class ReplanAction(BaseModel):
    text: str
    spell: str = ""  # empty = no spell cast
    hero: str = ""  # empty = not about a hero
    box_id: str = ""  # empty = not about one defense


class Replan(BaseModel):
    summary: str  # the plain-English rationale shown in the feed
    actions: list[ReplanAction]


class ReplanError(Exception):
    """The request does not fit the plan. Message is safe to show."""


def remaining(plan: dict[str, Any], used: UsedSoFar) -> tuple[dict[str, int], list[str]]:
    """What is left of the plan's spells and heroes. Raises ReplanError if the player says they used something the plan never had."""
    spells = {s["unit"]: s["count"] for s in plan["spells"]}
    for u in used.spells:
        if u.unit not in spells:
            raise ReplanError(f'"{u.unit}" is not one of the plan\'s spells.')
        if u.count < 1 or u.count > spells[u.unit]:
            raise ReplanError(
                f"The plan only had {spells[u.unit]} {u.unit}, so {u.count} cannot have been used."
            )
        spells[u.unit] -= u.count
    heroes = [h["hero"] for h in plan["hero_timing"]]
    for dead in used.heroes_dead:
        if dead not in heroes:
            raise ReplanError(f'"{dead}" is not a hero in the plan.')
    return {k: v for k, v in spells.items() if v > 0}, [
        h for h in heroes if h not in used.heroes_dead
    ]


def validate_replan(
    replan: Replan, spells_left: dict[str, int], heroes_left: list[str], box_ids: set[str]
) -> list[dict[str, Any]]:
    errors: list[dict[str, Any]] = []
    cast: dict[str, Any] = {}
    if not replan.actions:
        errors.append({"field": "actions", "text": "There are no actions."})
    if len(replan.actions) > MAX_ACTIONS:
        errors.append({"field": "actions", "text": f"More than {MAX_ACTIONS} actions."})
    for a in replan.actions:
        if a.spell:
            cast[a.spell] = cast.get(a.spell, 0) + 1
        if a.hero and a.hero not in heroes_left:
            errors.append(
                {"field": "actions", "text": f'Hero "{a.hero}" is not available any more.'}
            )
        if a.box_id and a.box_id not in box_ids:
            errors.append(
                {
                    "field": "actions",
                    "text": f'Target "{a.box_id}" does not exist on the scout map.',
                }
            )
    for spell, n in cast.items():
        if spell not in spells_left:
            errors.append({"field": "actions", "text": f'Spell "{spell}" is not left.'})
        elif n > spells_left[spell]:
            errors.append(
                {
                    "field": "actions",
                    "text": f"{n} {spell} cast, but only {spells_left[spell]} left.",
                }
            )
    return errors


def build_replan(
    run: dict[str, Any], scout_map: dict[str, Any], request: ReplanRequest, strategies: str = ""
) -> dict[str, Any]:
    """Returns the card: summary, actions, validator errors, the Critic's review, and what was left. Raises ReplanError / llm.LLMError."""
    plan = run["plan"]
    spells_left, heroes_left = remaining(plan, request.used_so_far)
    if request.surprise == "hero_died_early" and not request.used_so_far.heroes_dead:
        raise ReplanError("Say which hero died.")
    if request.surprise == "custom" and not request.custom_text.strip():
        raise ReplanError("Describe what went wrong.")

    data = {
        "scout": scout_view(scout_map),
        "plan": plan,
        "strategies": strategies,
        "surprise": {
            "kind": request.surprise,
            "what": SURPRISES[request.surprise],
            "player_note": llm.player_text(request.custom_text, CUSTOM_TEXT_MAX_LENGTH),
            "reported_by": "the player",
        },
        "seconds_elapsed": request.used_so_far.seconds_elapsed,
        "remaining_spells": [{"unit": k, "count": v} for k, v in spells_left.items()],
        "remaining_heroes": heroes_left,
    }
    box_ids = {i["id"] for i in scout_map["items"]}
    replayed_all = True
    suggestion: Any = None
    errors: list[dict[str, Any]] = []
    for _attempt in range(2):  # one retry when code finds a broken rule
        prompt_data = {
            **data,
            **(
                {"previous_suggestion": suggestion.model_dump(), "validator_errors": errors}
                if errors
                else {}
            ),
        }
        suggestion, replayed = llm.generate(
            model=settings.text_model,
            prompt=load_prompt("strategist_replan")
            + "\n\nDATA:\n"
            + json.dumps(prompt_data, indent=1),
            schema=Replan,
        )
        replayed_all &= replayed
        errors = validate_replan(suggestion, spells_left, heroes_left, box_ids)
        if not errors:
            break

    review_data = {
        **{
            k: data[k]
            for k in ("scout", "plan", "surprise", "remaining_spells", "remaining_heroes")
        },
        "suggestion": suggestion.model_dump(),
        "validator_errors": errors,
    }
    critique, replayed = llm.generate(
        model=settings.text_model,
        prompt=load_prompt("critic_replan") + "\n\nDATA:\n" + json.dumps(review_data, indent=1),
        schema=Critique,
    )
    replayed_all &= replayed
    objections = [{**o.model_dump(), "id": f"rp-{n}"} for n, o in enumerate(critique.objections, 1)]
    verdict = critique.verdict
    if verdict == "approve" and (
        errors or any(o["severity"] in ("high", "medium") for o in objections)
    ):
        verdict = "revise"  # code decides: a model cannot approve past a broken rule or a serious objection
    return {
        "surprise": request.surprise,
        "surprise_text": SURPRISES[request.surprise]
        + (f": {request.custom_text.strip()}" if request.custom_text.strip() else ""),
        "summary": suggestion.summary,
        "actions": [a.model_dump() for a in suggestion.actions],
        "remaining_spells": data["remaining_spells"],
        "remaining_heroes": heroes_left,
        "validator_errors": errors,
        "objections": objections,
        "verdict": verdict,
        "replayed": replayed_all,
    }
