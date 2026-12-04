import logging
from typing import Annotated

import coc
from fastapi import FastAPI, HTTPException, Query

from app import db, llm, rules
from app.config import settings
from app.village import VillageError, normalize_tag
from app.routes.benchmark import router as benchmark_router
from app.routes.clan import router as clan_router
from app.routes.memory import router as memory_router
from app.routes.runs import router as runs_router
from app.routes.rules import router as rules_router
from app.routes.scout import router as scout_router
from app.routes.village import router as village_router
from app.routes.ws import router as ws_router

from app.security import TAG_MAX_LENGTH, BodyLimitMiddleware, install_log_redaction  # noqa: E402

install_log_redaction()  # no secret may reach a log line, even inside a traceback
logger = logging.getLogger("war_council")

app = FastAPI(title="War Council")
app.add_middleware(BodyLimitMiddleware)
app.include_router(scout_router)
app.include_router(runs_router)
app.include_router(memory_router)
app.include_router(benchmark_router)
app.include_router(clan_router)
app.include_router(village_router)
app.include_router(rules_router)
app.include_router(ws_router)


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/usage")
async def usage():
    """Measured model usage since the server started (for the budget meter). Nothing here is estimated."""
    state = llm.budget_state(None)
    r = rules.load()
    server_cap = llm.usage["live_calls"] >= llm.MAX_CALLS
    cost = None
    if settings.price_input_per_mtok is not None and settings.price_output_per_mtok is not None:  # a cost is shown only when the player set a price table
        cost = {"amount": llm.usage["input_tokens"] / 1e6 * settings.price_input_per_mtok + llm.usage["output_tokens"] / 1e6 * settings.price_output_per_mtok, "currency": settings.price_currency}
    return {
        **llm.usage, "max_live_calls": llm.MAX_CALLS, "replay_mode": settings.replay,
        "blocked": state["blocked"] or server_cap, "blocked_reason": state["message"] or ("Model call budget reached. Restart the server to reset it." if server_cap else None),
        "budget": {"max_calls_per_run": r["max_calls_per_run"], "max_tokens_per_run": r["max_tokens_per_run"], "max_calls_per_day": r["max_calls_per_day"], "calls_today": db.calls_today()},
        "estimated_cost": cost,
    }


@app.get("/health/coc")
async def health_coc(tag: Annotated[str, Query(max_length=TAG_MAX_LENGTH)]):
    try:
        tag = normalize_tag(tag)
    except VillageError as e:
        raise HTTPException(400, str(e))
    if not settings.coc_email or not settings.coc_password:
        raise HTTPException(503, "COC_EMAIL and COC_PASSWORD are not set in backend/.env")
    client = coc.Client()
    try:
        await client.login(settings.coc_email, settings.coc_password)
        player = await client.get_player(tag.strip())
        return {"tag": player.tag, "name": player.name}
    except coc.NotFound:
        raise HTTPException(404, "Player not found. Check the tag.")
    except coc.InvalidCredentials:
        raise HTTPException(401, "Clash of Clans API login failed. Check COC_EMAIL and COC_PASSWORD.")
    except Exception:
        logger.exception("coc health check failed")
        raise HTTPException(502, "Could not reach the Clash of Clans API. Try again.")
    finally:
        await client.close()




