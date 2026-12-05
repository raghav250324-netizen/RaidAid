from typing import Annotated, Any

import coc
from fastapi import APIRouter, HTTPException
from fastapi import Path as PathParam
from starlette.concurrency import run_in_threadpool

from app import war_targets
from app.security import TAG_MAX_LENGTH
from app.village import VillageError, _login, normalize_tag

router = APIRouter()


def _war_data(war: coc.ClanWar) -> dict[str, Any]:
    def side(clan: coc.WarClan) -> list[dict[str, Any]]:
        return [
            {"tag": m.tag, "name": m.name, "town_hall": m.town_hall, "map_position": m.map_position}
            for m in clan.members
        ]

    return {
        "state": str(war.state),
        "is_cwl": bool(war.is_cwl),
        "team_size": war.team_size,
        "members": side(war.clan),
        "enemies": side(war.opponent),
    }


@router.get("/clan/{tag}/war/targets")
async def war_target_suggestions(
    tag: Annotated[str, PathParam(max_length=TAG_MAX_LENGTH)],
) -> dict[str, Any]:
    """For the clan's current war: suggested attack targets, each with a transparent score. Encode the # as %23 in the URL."""
    try:
        clan_tag = normalize_tag(tag)
        client = await _login()
    except VillageError as e:
        raise HTTPException(400, str(e)) from None
    try:
        try:
            war = await client.get_current_war(clan_tag)
        except coc.NotFound:
            raise HTTPException(404, "Clan not found. Check the clan tag.") from None
        except coc.PrivateWarLog:
            raise HTTPException(
                409, "The clan's war log is private, so the war cannot be read."
            ) from None
        except Exception:  # noqa: BLE001 - any CoC API failure becomes one friendly message
            raise HTTPException(
                502, "Could not read the clan's war from the Clash of Clans API. Try again."
            ) from None
        if war is None or war.state not in ("preparation", "inWar"):
            raise HTTPException(409, "The clan is not in a war right now.")
        data = _war_data(war)
        profiles, stats = await war_targets.fetch_profiles(
            client, [m["tag"] for m in data["members"]]
        )
    finally:
        await client.close()
    return await run_in_threadpool(war_targets.build_targets, data, profiles, stats)
