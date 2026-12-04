"""GET /memory: the lessons the Critic / Chief Reviewer wrote after real attack outcomes."""

from typing import Annotated

from fastapi import APIRouter, Query

from app import memory

router = APIRouter()

MAX_LESSONS = 50


@router.get("/memory")
async def get_memory(
    town_hall: Annotated[int | None, Query(ge=0, le=1000)] = None, limit: int = 10
):
    """Recent lessons, newest first. Optional filter by Town Hall level."""
    return {"lessons": memory.recent_lessons(town_hall, max(1, min(limit, MAX_LESSONS)))}
