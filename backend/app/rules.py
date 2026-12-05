"""The player's own rules, saved to knowledge/rules.json. Read by the village planner, the model gateway (budgets) and the rules check.
Code enforces them; the agents are only told about them."""

import json
from typing import Any

from app import db, game_data
from app.config import PLAYER_RULES_FILE

RULES_SETTING = (
    "rules"  # the settings-table key used instead of the file when storage is not a local file
)
RULES_FILE = PLAYER_RULES_FILE  # tests point this at a temporary file

MODES = ("offense", "defense", "balanced")
MAX_VIOLATIONS_SHOWN = 3  # priority_violations stops after this many examples
DEFAULTS = {
    "priority_mode": "balanced",
    "heroes_ready_hours_before_war": 12,
    "max_calls_per_run": 30,
    "max_tokens_per_run": 300_000,
    "max_calls_per_day": 300,
}
LIMITS = {  # (min, max) for each number
    "heroes_ready_hours_before_war": (0, 168),
    "max_calls_per_run": (1, 1000),
    "max_tokens_per_run": (1000, 10_000_000),
    "max_calls_per_day": (1, 10_000),
}
LABELS = {
    "priority_mode": "Priority",
    "heroes_ready_hours_before_war": "Hours heroes must be ready before war",
    "max_calls_per_run": "Max model calls per run",
    "max_tokens_per_run": "Max tokens per run",
    "max_calls_per_day": "Max model calls per day",
}


class RulesError(ValueError):
    """Message is safe to show to the user."""


def validate(data: dict[str, Any]) -> dict[str, Any]:
    out = {}
    mode = data.get("priority_mode", DEFAULTS["priority_mode"])
    if mode not in MODES:
        raise RulesError(f"Priority must be one of: {', '.join(MODES)}.")
    out["priority_mode"] = mode
    for key, (lo, hi) in LIMITS.items():
        v = data.get(key, DEFAULTS[key])
        if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
            raise RulesError(f"{LABELS[key]} must be a whole number from {lo:,} to {hi:,}.")
        out[key] = v
    return out


def load() -> dict[str, Any]:
    """The saved rules, with defaults for anything missing. A broken file falls back to the defaults (the editor shows them and can repair it)."""
    try:
        if (
            db.storage_kind() != "sqlite"
        ):  # hosted: the filesystem is read-only, so the rules live in the database
            text = db.get_setting(RULES_SETTING)
            return validate({**DEFAULTS, **(json.loads(text) if text else {})})
        return validate({**DEFAULTS, **json.loads(RULES_FILE.read_text(encoding="utf-8-sig"))})
    except (OSError, ValueError):
        return dict(DEFAULTS)


def save(data: dict[str, Any]) -> dict[str, Any]:
    rules = validate(data)
    if db.storage_kind() != "sqlite":
        db.set_setting(RULES_SETTING, json.dumps(rules))
        return rules
    RULES_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = RULES_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(rules, indent=2) + "\n", encoding="utf-8")
    tmp.replace(RULES_FILE)
    return rules


# ---- priority: how "offense / defense / balanced" orders the upgrade candidates ----


def _rank(mode: str, c: dict[str, Any]) -> int:
    """Lower = earlier. A defense is a building whose game-data type is Defense."""
    defense = c["lane"] == "builder" and game_data.building_type(c["name"]) == "Defense"
    order = {
        "offense": {"hero": 0, "lab": 1, "equipment": 2, "builder": 3, "defense": 4},
        "defense": {"defense": 0, "hero": 1, "builder": 2, "lab": 3, "equipment": 4},
        "balanced": {"hero": 0, "defense": 1, "lab": 2, "builder": 3, "equipment": 4},
    }[mode]
    return order["defense" if defense else c["lane"]]


def priority_names(mode: str, candidates: list[dict[str, Any]]) -> list[str]:
    """Item names in the order the mode prefers them (stable within a group)."""
    names: list[str] = []
    for c in sorted(candidates, key=lambda c: _rank(mode, c)):
        if c["name"] not in names:
            names.append(c["name"])
    return names


def priority_violations(
    mode: str, ranking: list[dict[str, Any]], candidates: list[dict[str, Any]]
) -> list[str]:
    """Pairs where the ranking puts an item before one that the mode prefers."""
    by_key = {c["key"]: c for c in candidates}
    ranked = [by_key[r["key"]] for r in ranking if r["key"] in by_key]
    bad = []
    for i, a in enumerate(ranked):
        for b in ranked[i + 1 :]:
            if _rank(mode, b) < _rank(mode, a):
                bad.append(f"{a['name']} is ranked before {b['name']}")
                break
        if len(bad) >= MAX_VIOLATIONS_SHOWN:
            break
    return bad
