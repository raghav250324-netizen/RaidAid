"""GET /memory: the lessons the Critic / Chief Reviewer wrote after real attack outcomes."""

from typing import Annotated, Any

from fastapi import APIRouter, Query

from app import memory

router = APIRouter()

MAX_LESSONS = 50  # the most lessons one response returns; a larger limit is lowered to this
DEFAULT_LESSONS = 10
MAX_TOWN_HALL_QUERY = 1000  # sanity bound; real Town Hall levels are far lower
MAX_LIMIT_QUERY = (
    10_000  # sanity bound on the query value itself (it is then clamped to MAX_LESSONS)
)


@router.get("/memory")
async def get_memory(
    town_hall: Annotated[int | None, Query(ge=0, le=MAX_TOWN_HALL_QUERY)] = None,
    limit: Annotated[int, Query(ge=0, le=MAX_LIMIT_QUERY)] = DEFAULT_LESSONS,
) -> dict[str, list[dict[str, Any]]]:
    """Recent lessons, newest first. Optional filter by Town Hall level."""
    return {"lessons": memory.recent_lessons(town_hall, max(1, min(limit, MAX_LESSONS)))}
