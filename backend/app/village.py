"""VillageState: what the player actually has unlocked, at real levels.
Built from the official API. Fields the API cannot tell us stay None (= Unknown):
hero upgrading status and army/spell capacity (these come from the village export, not built yet)."""

import asyncio
import json
from datetime import UTC
from pathlib import Path
from typing import Any

import coc
from coc.utils import correct_tag, is_valid_tag

from app import db
from app.config import DEMO_PACK, VILLAGE_RULES_FILE, settings
from app.security import UnsafePathError, safe_join

RULES_FILE = VILLAGE_RULES_FILE  # tests point this at a temporary file
REPLAY_PLAYERS = (
    DEMO_PACK / "players"
)  # raw API responses, saved on every live read and served when REPLAY=1
REPLAY_WARS = DEMO_PACK / "wars"  # the war windows we derived, saved the same way
MAX_HORIZON_DAYS = 30  # the village planner looks at most this far ahead
MAX_PERCENT = 100


def _saved_name(tag: str) -> str:
    return tag.lstrip("#").upper() + ".json"


def _replay_path(folder: Path, tag: str) -> Path:
    """The saved-data file for a tag, guaranteed to be inside `folder` (tags are normalized earlier, this is the second lock)."""
    try:
        return safe_join(folder, _saved_name(tag))
    except UnsafePathError:
        raise VillageError("That player tag does not look right. Example: #2PP") from None


# Facts only the village export can give. They stay None (= Unknown) until the export exists.
EXPORT_KEYS = (
    "army_capacity",
    "spell_capacity",
    "builders",
    "lab",
    "lab_level",
    "resources",
    "storages",
    "buildings",
)


class VillageError(Exception):
    """Message is safe to show to the user."""


TAG_MAX_CHARS = (
    15  # longest tag we accept, including the "#"; real Clash of Clans tags are shorter than this
)


def normalize_tag(tag: str) -> str:
    """A clean "#TAG": upper case, "O" read as "0", only the characters Clash of Clans tags use, and a sane length."""
    tag = tag.strip()
    if len(tag) > TAG_MAX_CHARS:  # also keeps a huge string away from the regex and from file names
        raise VillageError("That player tag does not look right. Example: #2PP")
    tag = correct_tag(tag)
    if not is_valid_tag(tag):
        raise VillageError("That player tag does not look right. Example: #2PP")
    return tag


def village_state_from_player(player: coc.Player) -> dict[str, Any]:
    units = [
        {
            "name": t.name,
            "kind": "siege" if t.is_siege_machine else "troop",
            "level": t.level,
            "housing_space": t.housing_space,
        }
        for t in player.home_troops
    ]
    units += [
        {"name": s.name, "kind": "spell", "level": s.level, "housing_space": s.housing_space}
        for s in player.spells
    ]
    heroes = [
        {
            "name": h.name,
            "level": h.level,
            "upgrading": None,
            "equipment": [{"name": e.name, "level": e.level} for e in h.equipment]
            if getattr(h, "equipment", None) is not None
            else None,
        }  # equipped, from the API
        for h in player.heroes
        if getattr(h, "is_home_base", True)
    ]
    equipment = [
        {"name": e.name, "level": e.level, "hero": e.hero}
        for e in player.equipment
        if getattr(e, "is_home_base", True)
    ]
    return {
        "player_tag": player.tag,
        "name": player.name,
        "town_hall": player.town_hall,
        "units": units,
        "heroes": heroes,
        "equipment": equipment,
        **{key: None for key in EXPORT_KEYS},
        "source": "api",
    }


def village_for_run(run: dict[str, Any]) -> dict[str, Any] | None:
    """The village a run planned with: the typed army stored on the run, or else the latest state for its player tag."""
    stored: dict[str, Any] | None = run.get("village")
    if stored:
        return stored
    return db.latest_village_state(run["player_tag"]) if run.get("player_tag") else None


def merge_known(fresh: dict[str, Any], previous: dict[str, Any] | None) -> dict[str, Any]:
    """Keep export-only facts (capacity, hero upgrading) from an earlier VillageState."""
    if not previous:
        return fresh
    for key in EXPORT_KEYS:
        fresh[key] = previous.get(key)
    old = {h["name"]: h.get("upgrading") for h in previous.get("heroes", [])}
    for hero in fresh["heroes"]:
        hero["upgrading"] = old.get(hero["name"])
    return fresh


async def _login() -> coc.Client:
    if not settings.coc_email or not settings.coc_password:
        raise VillageError("COC_EMAIL and COC_PASSWORD are not set in backend/.env")
    client = coc.Client(
        raw_attribute=True, timeout=settings.coc_timeout_seconds
    )  # raw_attribute keeps the raw API response so it can be saved for Replay
    try:
        await asyncio.wait_for(
            client.login(settings.coc_email, settings.coc_password), settings.coc_timeout_seconds
        )
    except coc.InvalidCredentials:
        raise VillageError(
            "Clash of Clans API login failed. Check COC_EMAIL and COC_PASSWORD."
        ) from None
    except Exception:  # noqa: BLE001 - any CoC API failure becomes one friendly message
        raise VillageError("Could not reach the Clash of Clans API. Try again.") from None
    return client


async def fetch_village_state(tag: str) -> dict[str, Any]:
    if settings.replay:  # Replay: no network, only data saved from an earlier live read
        path = _replay_path(REPLAY_PLAYERS, tag)
        if not path.exists():
            raise VillageError(
                "Replay mode is on and no saved data exists for this player. Set REPLAY=0 in backend/.env and read the player once to save it."
            )
        offline = coc.Client()
        offline._load_static()  # what login() does: the bundled game data, so troop and hero facts are available with no network
        player = coc.Player(
            data=json.loads(path.read_text(encoding="utf-8")), client=offline, load_game_data=True
        )
        state = {**village_state_from_player(player), "replay": True}
        return merge_known(state, db.latest_village_state(state["player_tag"]))
    client = await _login()
    try:
        player = await client.get_player(tag)
        state = village_state_from_player(player)
        try:  # keep the raw response so the demo still works without the API
            REPLAY_PLAYERS.mkdir(parents=True, exist_ok=True)
            _replay_path(REPLAY_PLAYERS, tag).write_text(
                json.dumps(player._raw_data), encoding="utf-8"
            )
        except (OSError, AttributeError, TypeError):
            pass
    except coc.NotFound:
        raise VillageError("Player not found. Check the tag.") from None
    except Exception:  # noqa: BLE001 - any CoC API failure becomes one friendly message
        raise VillageError("Could not reach the Clash of Clans API. Try again.") from None
    finally:
        await client.close()
    state = merge_known(state, db.latest_village_state(state["player_tag"]))
    db.save_village_state(state)
    return state


def _utc(ts: coc.Timestamp) -> str:
    dt = ts.time
    dt = dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)
    return str(dt.isoformat())


async def fetch_war_windows(clan_tag: str) -> tuple[list[dict[str, Any]], str]:
    """The clan's current war as [{start, end, state, source}] plus a note. Later wars are not known to the API, so they are Unknown.
    A live read is saved for Replay; with REPLAY=1 the saved result is served and the API is not called."""
    if settings.replay:
        path = _replay_path(REPLAY_WARS, clan_tag)
        if not path.exists():
            raise VillageError(
                "Replay mode is on and no saved war data exists for this clan. Set REPLAY=0 in backend/.env and read the war once to save it."
            )
        saved = json.loads(path.read_text(encoding="utf-8"))
        return saved["windows"], "Replay: " + saved["note"]
    result = await _fetch_war_windows_live(clan_tag)
    try:
        REPLAY_WARS.mkdir(parents=True, exist_ok=True)
        _replay_path(REPLAY_WARS, clan_tag).write_text(
            json.dumps({"windows": result[0], "note": result[1]}), encoding="utf-8"
        )
    except OSError:
        pass
    return result


async def _fetch_war_windows_live(clan_tag: str) -> tuple[list[dict[str, Any]], str]:
    client = await _login()
    try:
        war = await client.get_current_war(clan_tag)
    except coc.NotFound:
        raise VillageError("Clan not found. Check the clan tag.") from None
    except coc.PrivateWarLog:
        return [], "The clan's war log is private, so the war schedule is Unknown."
    except Exception:  # noqa: BLE001 - any CoC API failure becomes one friendly message
        raise VillageError(
            "Could not read the clan's war from the Clash of Clans API. Try again."
        ) from None
    finally:
        await client.close()
    if war is None or war.state not in ("preparation", "inWar"):
        return [], "The clan is not in a war right now. Future wars are Unknown."
    source = (
        "Clan War League (current round; the round number is Unknown)"
        if getattr(war, "is_cwl", False)
        else "Regular clan war"
    )
    return [
        {
            "start": _utc(war.start_time),
            "end": _utc(war.end_time),
            "state": war.state,
            "source": source,
        }
    ], f"{source}. Only the current war is known."


async def fetch_player_attack(clan_tag: str, player_tag: str) -> dict[str, Any]:
    """The player's latest attack in the clan's current war: {stars, destruction}."""
    client = await _login()
    try:
        war = await client.get_current_war(clan_tag)
    except coc.NotFound:
        raise VillageError("Clan not found. Check the clan tag.") from None
    except coc.PrivateWarLog:
        raise VillageError("The clan's war log is private, so the attack cannot be read.") from None
    except Exception:  # noqa: BLE001 - any CoC API failure becomes one friendly message
        raise VillageError(
            "Could not read the clan's war from the Clash of Clans API. Try again."
        ) from None
    finally:
        await client.close()
    member = war.get_member(player_tag) if war is not None else None
    if member is None:
        raise VillageError("This player is not in the clan's current war.")
    if not member.attacks:
        raise VillageError("This player has not attacked in the current war yet.")
    attack = member.attacks[-1]
    return {"stars": attack.stars, "destruction": attack.destruction}


def load_rules() -> dict[str, Any]:
    """knowledge/village_rules.json, validated. Raises VillageError with a friendly message."""
    try:
        rules: dict[str, Any] = json.loads(
            RULES_FILE.read_text(encoding="utf-8-sig")
        )  # utf-8-sig: Windows editors often add a BOM
    except FileNotFoundError:
        raise VillageError("knowledge/village_rules.json is missing.") from None
    except ValueError:
        raise VillageError("knowledge/village_rules.json is not valid JSON.") from None
    from app import rules as player_rules

    rules["heroes_ready_hours_before_war"] = player_rules.load()[
        "heroes_ready_hours_before_war"
    ]  # the Rules page owns this one
    rules.setdefault("priority", [])
    problems = []
    if not isinstance(rules["priority"], list) or not all(
        isinstance(p, str) for p in rules["priority"]
    ):
        problems.append(
            '"priority" must be a list of item names (it may be empty: then the Priority rule on the Rules page chooses the order)'
        )
    if (
        not isinstance(rules.get("horizon_days"), int)
        or not 1 <= rules["horizon_days"] <= MAX_HORIZON_DAYS
    ):
        problems.append(f'"horizon_days" must be a whole number from 1 to {MAX_HORIZON_DAYS}')
    if (
        not isinstance(rules.get("heroes_ready_hours_before_war"), (int, float))
        or rules["heroes_ready_hours_before_war"] < 0
    ):
        problems.append('"heroes_ready_hours_before_war" must be a number, 0 or more')
    if (
        not isinstance(rules.get("storage_near_full_pct"), (int, float))
        or not 1 <= rules["storage_near_full_pct"] <= MAX_PERCENT
    ):
        problems.append(f'"storage_near_full_pct" must be a number from 1 to {MAX_PERCENT}')
    if problems:
        raise VillageError("Fix knowledge/village_rules.json: " + "; ".join(problems) + ".")
    return rules
