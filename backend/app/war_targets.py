"""Clan war target matcher. Code scores every (our member, enemy base) pair and picks the assignments; the Critic only flags weak ones.

Score for a pair, out of 100 (weights are stated in RULES and sent to the UI):
  Town Hall part (max 50): 50 when equal; minus 25 per level our member is BELOW the enemy; minus 10 per level ABOVE; never below 0.
  Hero part (max 50): 50 x average over the heroes that exist at the enemy's Town Hall of (our hero level / the maximum level at that Town Hall, capped at 1).
A hero we do not own counts as level 0. If a profile could not be read, the score is Unknown and that member is not auto-assigned."""

import asyncio
import json
from typing import Any

import coc
from pydantic import BaseModel

from app import db, game_data, llm
from app.agents.strategist import PLAYER_NAME_MAX_LENGTH, load_prompt
from app.config import settings

TH_MAX_POINTS, HERO_MAX_POINTS = 50, 50
PENALTY_BELOW, PENALTY_ABOVE = 25, 10
WEAK_BELOW = 60  # a pair scoring under this is flagged weak by code
PROFILE_TTL_SECONDS = 600  # profiles are cached for 10 minutes
CONCURRENCY = 5  # at most this many profile requests at once

RULES = {
    "town_hall": f"{TH_MAX_POINTS} points when equal, minus {PENALTY_BELOW} per Town Hall level below the enemy, minus {PENALTY_ABOVE} per level above (not below 0).",
    "heroes": f"{HERO_MAX_POINTS} x average of (hero level / max level at the enemy's Town Hall, capped at 1) over the heroes available at that Town Hall.",
    "weak": f"A match scoring under {WEAK_BELOW} out of 100 is flagged weak.",
    "attacks": "One suggested target per member (their first attack). Each enemy base is suggested once.",
}


class MatchFlag(BaseModel):
    member_tag: str
    reason: str


class MatchFlags(BaseModel):
    flags: list[MatchFlag]


# ---------- profiles ----------


def profile_from_player(player: coc.Player) -> dict[str, Any]:
    return {
        "tag": player.tag,
        "name": player.name,
        "town_hall": player.town_hall,
        "heroes": [
            {"name": h.name, "level": h.level}
            for h in player.heroes
            if getattr(h, "is_home_base", True)
        ],
    }


async def fetch_profiles(
    client: coc.Client, tags: list[str]
) -> tuple[dict[str, dict[str, Any] | None], dict[str, Any]]:
    """{tag: profile or None (could not be read)} and counts. Cached in SQLite; at most CONCURRENCY requests at once."""
    sem, stats = asyncio.Semaphore(CONCURRENCY), {"cached": 0, "fetched": 0, "unknown": 0}

    async def one(tag: str) -> tuple[str, dict[str, Any] | None]:
        cached = db.get_profile(tag, PROFILE_TTL_SECONDS)
        if cached is not None:
            stats["cached"] += 1
            return tag, cached
        async with sem:
            try:
                profile = profile_from_player(await client.get_player(tag))
            except (
                Exception  # noqa: BLE001
            ):  # not found, maintenance, rate limited: that member's hero levels stay Unknown
                stats["unknown"] += 1
                return tag, None
        db.save_profile(tag, profile)
        stats["fetched"] += 1
        return tag, profile

    return dict(await asyncio.gather(*(one(t) for t in tags))), stats


# ---------- scoring ----------


def hero_readiness(
    profile: dict[str, Any], enemy_town_hall: int
) -> tuple[float | None, list[dict[str, Any]]]:
    """Average of (level / max level at the enemy's Town Hall) over the heroes available there. None if no hero is available."""
    owned = {h["name"]: h["level"] for h in profile["heroes"]}
    detail = []
    for name in game_data.home_hero_names():
        top = game_data.max_hero_level(name, enemy_town_hall)
        if top:
            detail.append({"hero": name, "level": owned.get(name, 0), "max_at_enemy_th": top})
    if not detail:
        return None, detail
    return sum(min(d["level"] / d["max_at_enemy_th"], 1) for d in detail) / len(detail), detail


def score_pair(
    member: dict[str, Any], profile: dict[str, Any] | None, enemy: dict[str, Any]
) -> dict[str, Any]:
    diff = member["town_hall"] - enemy["town_hall"]
    th_points = max(
        0, TH_MAX_POINTS - (PENALTY_BELOW * -diff if diff < 0 else PENALTY_ABOVE * diff)
    )
    ready, detail = hero_readiness(profile, enemy["town_hall"]) if profile else (None, [])
    hero_points = None if ready is None else round(HERO_MAX_POINTS * ready, 1)
    score = None if hero_points is None else round(th_points + hero_points, 1)
    return {
        "th_diff": diff,
        "th_points": th_points,
        "hero_points": hero_points,
        "hero_detail": detail,
        "score": score,
    }


def _reason(member: dict[str, Any], enemy: dict[str, Any], s: dict[str, Any]) -> str:
    th = (
        "same Town Hall"
        if s["th_diff"] == 0
        else f"{abs(s['th_diff'])} Town Hall level(s) {'below' if s['th_diff'] < 0 else 'above'} the enemy"
    )
    if s["hero_points"] is None:
        return f"{th} ({s['th_points']} of {TH_MAX_POINTS} points). Hero levels are Unknown."
    return f"{th} ({s['th_points']} of {TH_MAX_POINTS}); heroes {s['hero_points']} of {HERO_MAX_POINTS}."


def assign(
    members: list[dict[str, Any]],
    enemies: list[dict[str, Any]],
    profiles: dict[str, dict[str, Any] | None],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Greedy: best-scoring pairs first, each member and each enemy base used once. Ties: the smaller map-position gap, then lower positions."""
    pairs = []
    for m in members:
        for e in enemies:
            s = score_pair(m, profiles.get(m["tag"]), e)
            if s["score"] is not None:
                pairs.append((s, m, e))
    pairs.sort(
        key=lambda p: (
            -p[0]["score"],
            abs(p[1]["map_position"] - p[2]["map_position"]),
            p[1]["map_position"],
            p[2]["map_position"],
        )
    )
    used_m, used_e, out = set(), set(), []
    for s, m, e in pairs:
        if m["tag"] in used_m or e["tag"] in used_e:
            continue
        used_m.add(m["tag"])
        used_e.add(e["tag"])
        out.append(
            {
                "member": m,
                "enemy": e,
                "score": s["score"],
                "components": {
                    k: s[k] for k in ("th_diff", "th_points", "hero_points", "hero_detail")
                },
                "reason": _reason(m, e, s),
                "weak": s["score"] < WEAK_BELOW,
                "critic_flag": None,
            }
        )
    out.sort(key=lambda a: a["enemy"]["map_position"])
    left = [
        {
            "member": m,
            "reason": "Hero levels are Unknown (profile could not be read)."
            if profiles.get(m["tag"]) is None
            else "No enemy base left to assign.",
        }
        for m in members
        if m["tag"] not in used_m
    ]
    return out, left


def critic_flags(assignments: list[dict[str, Any]]) -> dict[str, Any]:
    """The Critic names weak matches. Flags for members that are not in the assignments are dropped."""
    if not assignments:
        return {"status": "skipped", "reason": "No assignments to check.", "flags": []}
    data = [
        {
            "member_tag": a["member"]["tag"],
            "member": llm.player_text(
                str(a["member"]["name"]), PLAYER_NAME_MAX_LENGTH
            ),  # names are chosen by other players: fenced as untrusted text
            "member_town_hall": a["member"]["town_hall"],
            "enemy_position": a["enemy"]["map_position"],
            "enemy_town_hall": a["enemy"]["town_hall"],
            "score": a["score"],
            "reason": a["reason"],
            "flagged_weak_by_code": a["weak"],
        }
        for a in assignments
    ]
    prompt = (
        load_prompt("critic_targets")
        + "\n\nDATA:\n"
        + json.dumps({"rules": RULES, "assignments": data}, indent=1)
    )
    try:
        result, replayed = llm.generate(model=settings.text_model, prompt=prompt, schema=MatchFlags)
    except llm.LLMError as e:
        return {"status": "unavailable", "reason": str(e), "flags": []}
    known, seen, flags = {a["member"]["tag"] for a in assignments}, set(), []
    for f in result.flags:
        if f.member_tag in known and f.member_tag not in seen:
            seen.add(f.member_tag)
            flags.append(f.model_dump())
    return {"status": "ok", "reason": "", "flags": flags, "replayed": replayed}


def build_targets(
    war: dict[str, Any],
    profiles: dict[str, dict[str, Any] | None],
    stats: dict[str, Any],
    with_critic: bool = True,
) -> dict[str, Any]:
    members = [
        {**m, "heroes": (profiles.get(m["tag"]) or {}).get("heroes")} for m in war["members"]
    ]
    assignments, unassigned = assign(members, war["enemies"], profiles)
    critic: dict[str, Any] = (
        critic_flags(assignments)
        if with_critic
        else {"status": "skipped", "reason": "", "flags": []}
    )
    by_tag = {f["member_tag"]: f["reason"] for f in critic["flags"]}
    for a in assignments:
        a["critic_flag"] = by_tag.get(a["member"]["tag"])
    return {
        "war": {k: war[k] for k in ("state", "is_cwl", "team_size")},
        "rules": RULES,
        "assignments": assignments,
        "unassigned": unassigned,
        "critic": critic,
        "profiles": stats,
    }
