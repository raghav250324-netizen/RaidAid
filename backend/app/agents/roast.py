"""Roast My Base: the Critic / Chief Reviewer looks at the player's own base and suggests up to 5 defense moves.
Code drops any move that cites a box that is not on the map, so every suggestion points at something that exists."""

import json
from typing import Any

from pydantic import BaseModel

from app import llm
from app.agents.critic import FORBIDDEN
from app.agents.strategist import load_prompt, scout_view
from app.checks.overlays import build_overlays
from app.checks.vulnerability import compute_vulnerability
from app.config import settings

MAX_MOVES = 5


class Move(BaseModel):
    text: str
    box_ids: list[str]
    reason: str


class DefenseMoves(BaseModel):
    moves: list[Move]


def run_roast_moves(scout_map: dict[str, Any]) -> tuple[list[dict[str, Any]], int, bool]:
    """Returns (moves, number dropped by the code checks, replayed)."""
    overlays = build_overlays(scout_map, priority=[])
    data = {
        "scout": scout_view(scout_map),
        "vulnerability": {
            "score": (v := compute_vulnerability(scout_map))["score"],
            "factors": [{k: f[k] for k in ("label", "value", "detail")} for f in v["factors"]],
        },
        "best_spell_spots": {
            spell: [{"covers": s["covered_ids"]} for s in g["spots"]]
            for spell, g in overlays["spell_spots"].items()
        },
    }
    prompt = load_prompt("roast_moves") + "\n\nDATA:\n" + json.dumps(data, indent=1)
    result, replayed = llm.generate(model=settings.text_model, prompt=prompt, schema=DefenseMoves)
    ids = {i["id"] for i in scout_map["items"]}
    moves: list[dict[str, Any]] = []
    for m in result.moves:
        ok = (
            bool(m.box_ids)
            and all(b in ids for b in m.box_ids)
            and not FORBIDDEN.search(m.text + " " + m.reason)
        )
        if ok and len(moves) < MAX_MOVES:
            moves.append(m.model_dump())
    return moves, len(result.moves) - len(moves), replayed
