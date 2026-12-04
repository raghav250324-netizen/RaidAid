from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app import rules
from app.config import settings

router = APIRouter()


class RulesBody(BaseModel):
    priority_mode: str
    heroes_ready_hours_before_war: int
    max_calls_per_run: int
    max_tokens_per_run: int
    max_calls_per_day: int


def _payload(current: dict) -> dict:
    return {
        "rules": current,
        "modes": list(rules.MODES),
        "labels": rules.LABELS,
        "limits": rules.LIMITS,
        "price_table_set": settings.price_input_per_mtok is not None
        and settings.price_output_per_mtok is not None,
    }


@router.get("/rules")
async def get_rules():
    return _payload(rules.load())


@router.put("/rules")
async def put_rules(body: RulesBody):
    """Saved to knowledge/rules.json. The next run uses them."""
    try:
        return _payload(rules.save(body.model_dump()))
    except rules.RulesError as e:
        raise HTTPException(400, str(e)) from None
