import asyncio
import logging
from typing import Annotated, Any

import coc
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import db, llm, rules
from app.config import settings
from app.routes.army import router as army_router
from app.routes.benchmark import router as benchmark_router
from app.routes.clan import router as clan_router
from app.routes.memory import router as memory_router
from app.routes.rules import router as rules_router
from app.routes.runs import router as runs_router
from app.routes.scout import router as scout_router
from app.routes.village import router as village_router
from app.routes.ws import router as ws_router
from app.security import (
    SECURITY_HEADERS,
    TAG_MAX_LENGTH,
    BodyLimitMiddleware,
    RateLimitMiddleware,
    SecurityHeadersMiddleware,
    install_log_redaction,
)
from app.village import VillageError, normalize_tag

install_log_redaction()  # no secret may reach a log line, even inside a traceback
logger = logging.getLogger("war_council")

app = FastAPI(title="RaidAid")
# The last middleware added is the outermost: headers wrap everything, then CORS, then the rate limit, then the body limit.
app.add_middleware(BodyLimitMiddleware)
app.add_middleware(RateLimitMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins(),  # only the configured frontend (FRONTEND_ORIGIN), never "*"
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Content-Type"],
)
app.add_middleware(SecurityHeadersMiddleware)


@app.exception_handler(Exception)
async def unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    """Any bug we did not foresee: log it (redacted) and answer with a plain message, never a stack trace."""
    logger.error("Unhandled error on %s %s", request.method, request.url.path, exc_info=exc)
    return JSONResponse(
        {"detail": "Something went wrong on the server. Try again."},
        status_code=500,
        headers={n.decode(): v.decode() for n, v in SECURITY_HEADERS},
    )


app.include_router(scout_router)
app.include_router(runs_router)
app.include_router(memory_router)
app.include_router(benchmark_router)
app.include_router(clan_router)
app.include_router(village_router)
app.include_router(rules_router)
app.include_router(army_router)
app.include_router(ws_router)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/usage")
async def usage() -> dict[str, Any]:
    """Measured model usage since the server started (for the budget meter). Nothing here is estimated."""
    state = llm.budget_state(None)
    r = rules.load()
    # One process (local): the in-memory counters. Hosted, where requests land on different instances: the shared call log.
    totals = db.usage_totals() if db.storage_kind() != "sqlite" else llm.usage
    server_cap = totals["live_calls"] >= llm.MAX_CALLS
    cost = None
    if (
        settings.price_input_per_mtok is not None and settings.price_output_per_mtok is not None
    ):  # a cost is shown only when the player set a price table
        cost = {
            "amount": totals["input_tokens"] / 1e6 * settings.price_input_per_mtok
            + totals["output_tokens"] / 1e6 * settings.price_output_per_mtok,
            "currency": settings.price_currency,
        }
    calls_today = db.calls_today()
    return {
        **totals,
        "max_live_calls": llm.MAX_CALLS,
        # What is left before a cap stops new model calls: this server process (LLM_MAX_CALLS) and today (Rules).
        "remaining_live_calls": max(0, llm.MAX_CALLS - totals["live_calls"]),
        "remaining_calls_today": max(0, r["max_calls_per_day"] - calls_today),
        "replay_mode": settings.replay,
        "storage": db.storage_kind(),
        "blocked": state["blocked"] or server_cap,
        "blocked_reason": state["message"]
        or (
            "Model call budget reached. Restart the server (or raise LLM_MAX_CALLS) to reset it."
            if server_cap
            else None
        ),
        "budget": {
            "max_calls_per_run": r["max_calls_per_run"],
            "max_tokens_per_run": r["max_tokens_per_run"],
            "max_calls_per_day": r["max_calls_per_day"],
            "calls_today": calls_today,
        },
        "estimated_cost": cost,
    }


@app.get("/health/coc")
async def health_coc(tag: Annotated[str, Query(max_length=TAG_MAX_LENGTH)]) -> dict[str, Any]:
    try:
        tag = normalize_tag(tag)
    except VillageError as e:
        raise HTTPException(400, str(e)) from None
    if not settings.coc_email or not settings.coc_password:
        raise HTTPException(503, "COC_EMAIL and COC_PASSWORD are not set in backend/.env")
    client = coc.Client(timeout=settings.coc_timeout_seconds)
    try:
        await asyncio.wait_for(
            client.login(settings.coc_email, settings.coc_password), settings.coc_timeout_seconds
        )
        player = await client.get_player(tag.strip())
        return {"tag": player.tag, "name": player.name}
    except coc.NotFound:
        raise HTTPException(404, "Player not found. Check the tag.") from None
    except coc.InvalidCredentials:
        raise HTTPException(
            401, "Clash of Clans API login failed. Check COC_EMAIL and COC_PASSWORD."
        ) from None
    except Exception:
        logger.exception("coc health check failed")
        raise HTTPException(502, "Could not reach the Clash of Clans API. Try again.") from None
    finally:
        await client.close()
