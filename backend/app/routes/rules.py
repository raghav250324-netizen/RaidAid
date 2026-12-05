from typing import Annotated, Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app import rules
from app.config import settings

router = APIRouter()


MODE_MAX_LENGTH = 16
# A sanity bound for every number. The exact range of each rule (rules.LIMITS) is checked by rules.validate,
# which answers with a message that names the rule and its range.
RuleNumber = Annotated[int, Field(ge=0, le=100_000_000)]


class RulesBody(BaseModel):
    priority_mode: str = Field(max_length=MODE_MAX_LENGTH)
    heroes_ready_hours_before_war: RuleNumber
    max_calls_per_run: RuleNumber
    max_tokens_per_run: RuleNumber
    max_calls_per_day: RuleNumber


def _payload(current: dict[str, Any]) -> dict[str, Any]:
    return {
        "rules": current,
        "modes": list(rules.MODES),
        "labels": rules.LABELS,
        "limits": rules.LIMITS,
        "price_table_set": settings.price_input_per_mtok is not None
        and settings.price_output_per_mtok is not None,
    }


@router.get("/rules")
async def get_rules() -> dict[str, Any]:
    return _payload(rules.load())


@router.put("/rules")
async def put_rules(body: RulesBody) -> dict[str, Any]:
    """Saved to knowledge/rules.json. The next run uses them."""
    try:
        return _payload(rules.save(body.model_dump()))
    except rules.RulesError as e:
        raise HTTPException(400, str(e)) from None
