"""GET /army/options: what a typed army may contain at a Town Hall level, from the bundled game data only."""

from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query

from app.manual_army import army_options, max_town_hall

router = APIRouter()


@router.get("/army/options")
async def get_army_options(
    town_hall: Annotated[int, Query(ge=1, le=50)],
) -> dict[str, Any]:
    """Troops, siege machines, spells and heroes unlocked at this Town Hall, with housing space and hero level limits."""
    top = max_town_hall()
    if town_hall > top:
        raise HTTPException(400, f"Town Hall levels go up to {top} in the game data.")
    return army_options(town_hall)
