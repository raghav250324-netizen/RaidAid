"""VillageState: what the player actually has unlocked, at real levels.
Built from the official API. Fields the API cannot tell us stay None (= Unknown):
hero upgrading status and army/spell capacity (these come from the village export, not built yet)."""
import coc
from coc.utils import correct_tag, is_valid_tag

from app import db
from app.config import settings


class VillageError(Exception):
    """Message is safe to show to the user."""


def normalize_tag(tag: str) -> str:
    tag = correct_tag(tag.strip())
    if not is_valid_tag(tag):
        raise VillageError("That player tag does not look right. Example: #2PP")
    return tag


def village_state_from_player(player) -> dict:
    units = [
        {"name": t.name, "kind": "siege" if t.is_siege_machine else "troop", "level": t.level, "housing_space": t.housing_space}
        for t in player.home_troops
    ]
    units += [{"name": s.name, "kind": "spell", "level": s.level, "housing_space": s.housing_space} for s in player.spells]
    heroes = [{"name": h.name, "level": h.level, "upgrading": None} for h in player.heroes if getattr(h, "is_home_base", True)]
    return {
        "player_tag": player.tag,
        "name": player.name,
        "town_hall": player.town_hall,
        "units": units,
        "heroes": heroes,
        "army_capacity": None,
        "spell_capacity": None,
        "source": "api",
    }


def merge_known(fresh: dict, previous: dict | None) -> dict:
    """Keep export-only facts (capacity, hero upgrading) from an earlier VillageState."""
    if not previous:
        return fresh
    for key in ("army_capacity", "spell_capacity"):
        fresh[key] = previous.get(key)
    old = {h["name"]: h.get("upgrading") for h in previous.get("heroes", [])}
    for hero in fresh["heroes"]:
        hero["upgrading"] = old.get(hero["name"])
    return fresh


async def fetch_village_state(tag: str) -> dict:
    if not settings.coc_email or not settings.coc_password:
        raise VillageError("COC_EMAIL and COC_PASSWORD are not set in backend/.env")
    client = coc.Client()
    try:
        await client.login(settings.coc_email, settings.coc_password)
        player = await client.get_player(tag)
        state = village_state_from_player(player)
    except coc.NotFound:
        raise VillageError("Player not found. Check the tag.")
    except coc.InvalidCredentials:
        raise VillageError("Clash of Clans API login failed. Check COC_EMAIL and COC_PASSWORD.")
    except VillageError:
        raise
    except Exception:
        raise VillageError("Could not reach the Clash of Clans API. Try again.")
    finally:
        await client.close()
    state = merge_known(state, db.latest_village_state(state["player_tag"]))
    db.save_village_state(state)
    return state
