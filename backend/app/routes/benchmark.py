import json

from fastapi import APIRouter, HTTPException

from app.config import BACKEND_DIR

router = APIRouter()

BENCHMARK_FILE = BACKEND_DIR.parent / "demo_pack" / "benchmark.json"
COMMAND = (
    "cd backend; uv run python ../scripts/benchmark.py --village ../demo_pack/exports/village.json"
)


@router.get("/benchmark")
async def get_benchmark():
    """The measured baseline-vs-pipeline comparison written by scripts/benchmark.py."""
    if not BENCHMARK_FILE.exists():
        raise HTTPException(404, f"No benchmark has been run yet. Run: {COMMAND}")
    try:
        return json.loads(BENCHMARK_FILE.read_text(encoding="utf8"))
    except ValueError:
        raise HTTPException(
            500, f"demo_pack/benchmark.json is not valid JSON. Run it again: {COMMAND}"
        ) from None
