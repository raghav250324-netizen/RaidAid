import logging

import coc
from fastapi import FastAPI, HTTPException

from app import llm
from app.config import settings
from app.routes.benchmark import router as benchmark_router
from app.routes.clan import router as clan_router
from app.routes.memory import router as memory_router
from app.routes.runs import router as runs_router
from app.routes.scout import router as scout_router
from app.routes.village import router as village_router
from app.routes.ws import router as ws_router

logger = logging.getLogger("war_council")

app = FastAPI(title="War Council")
app.include_router(scout_router)
app.include_router(runs_router)
app.include_router(memory_router)
app.include_router(benchmark_router)
app.include_router(clan_router)
app.include_router(village_router)
app.include_router(ws_router)


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/usage")
async def usage():
    """Measured model usage since the server started (for the budget meter). Nothing here is estimated."""
    return {**llm.usage, "max_live_calls": llm.MAX_CALLS, "replay_mode": settings.replay}


@app.get("/health/coc")
async def health_coc(tag: str):
    if not tag.strip():
        raise HTTPException(400, "Please provide a player tag, e.g. ?tag=%232PP")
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




