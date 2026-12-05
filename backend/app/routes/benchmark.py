import json
from typing import Any

from fastapi import APIRouter, HTTPException

from app import config

router = APIRouter()

BENCHMARK_FILE = config.BENCHMARK_FILE  # tests point this at a temporary file
COMMAND = (
    "cd backend; uv run python ../scripts/benchmark.py --village ../demo_pack/exports/village.json"
)


@router.get("/benchmark")
async def get_benchmark() -> dict[str, Any]:
    """The measured baseline-vs-pipeline comparison written by scripts/benchmark.py.

    Before any benchmark has been run this answers 200 "not_measured" (not 404), so the UI can show an
    empty state without a failed request."""
    if not BENCHMARK_FILE.exists():
        return {"status": "not_measured", "command": COMMAND}
    try:
        result: dict[str, Any] = json.loads(BENCHMARK_FILE.read_text(encoding="utf-8"))
        return result
    except ValueError:
        raise HTTPException(
            500, f"demo_pack/benchmark.json is not valid JSON. Run it again: {COMMAND}"
        ) from None
