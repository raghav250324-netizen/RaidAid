"""Baseline vs our pipeline on demo_pack/screenshots. Saves demo_pack/benchmark.json.

Usage (from backend/):
  uv run python ../scripts/benchmark.py --village ../demo_pack/exports/village.json
  uv run python ../scripts/benchmark.py --player-tag "#2PP"      (reads the player from the official API)
  uv run python ../scripts/benchmark.py                          (detection only: no plans without a village)
Each screenshot needs demo_pack/ground_truth/<name>.json: {"town_hall": 14, "items": [{"label", "box_2d"}]}.
Set REPLAY=1 in backend/.env to reuse recorded model responses."""
import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app import benchmark  # noqa: E402
from app.village import VillageError, fetch_village_state, normalize_tag  # noqa: E402


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--village", help="a saved VillageState JSON file")
    p.add_argument("--player-tag", help="read the village from the official API")
    p.add_argument("--town-hall", type=int, help="enemy Town Hall level when the ground truth has none")
    args = p.parse_args()

    village = None
    if args.village:
        village = json.loads(Path(args.village).read_text(encoding="utf-8"))
    elif args.player_tag:
        try:
            village = asyncio.run(fetch_village_state(normalize_tag(args.player_tag)))
        except VillageError as e:
            sys.exit(str(e))

    result = benchmark.run_benchmark(village=village, default_town_hall=args.town_hall)
    print(f"Wrote {benchmark.BENCHMARK_FILE}  ({len(result['images'])} image(s), {len(result['skipped'])} skipped)")
    for s in result["skipped"]:
        print(f"  skipped {s['name']}: {s['reason']}")
    for name, s in result["summary"].items():
        t = s["detection"]["total"]
        fmt = lambda v: "n/a" if v is None else f"{v:.2f}"  # noqa: E731
        print(f"  {name:<10} precision {fmt(t['precision'])}  recall {fmt(t['recall'])}  latency {s['latency_s']}s  calls {s['usage']['live_calls']}+{s['usage']['replayed_calls']} replayed  validator errors {s['validator_errors']}")


if __name__ == "__main__":
    main()
