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
    """The measured baseline-vs-pipeline comparison written by scripts/benchmark.py.

    Before any benchmark has been run this answers 200 "not_measured" (not 404), so the UI can show an
    empty state without a failed request."""
    if not BENCHMARK_FILE.exists():
        return {"status": "not_measured", "command": COMMAND}
    try:
        return json.loads(BENCHMARK_FILE.read_text(encoding="utf-8"))
    except ValueError:
        raise HTTPException(
            500, f"demo_pack/benchmark.json is not valid JSON. Run it again: {COMMAND}"
        ) from None
