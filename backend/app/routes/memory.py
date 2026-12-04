from fastapi import APIRouter

from app import memory

router = APIRouter()


@router.get("/memory")
async def get_memory(town_hall: int | None = None, limit: int = 10):
    """Recent lessons, newest first. Optional filter by Town Hall level."""
    return {"lessons": memory.recent_lessons(town_hall, max(1, min(limit, 50)))}
