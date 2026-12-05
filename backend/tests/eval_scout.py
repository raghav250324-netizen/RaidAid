"""Compare a saved ScoutMap with ground truth and print found / missed / extra per label.

Usage (from backend/):  uv run python tests/eval_scout.py <scout_id> <name>
Ground truth: demo_pack/ground_truth/<name>.json  ->  {"items": [{"label": "Cannon", "box_2d": [ymin, xmin, ymax, xmax]}, ...]}
"""

import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import db

GROUND_TRUTH_DIR = Path(__file__).resolve().parents[2] / "demo_pack" / "ground_truth"
MIN_IOU = (
    0.3  # a detection matches a real defense if same label and boxes overlap at least this much
)


def iou(a: list[float], b: list[float]) -> float:
    y1, x1, y2, x2 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, y2 - y1) * max(0, x2 - x1)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union else 0.0


def compare(
    detected: list[dict[str, Any]], truth: list[dict[str, Any]]
) -> dict[str, dict[str, int]]:
    """Greedy best-overlap matching per label. Returns {label: {found, missed, extra}}."""
    result: defaultdict[str, dict[str, int]] = defaultdict(
        lambda: {"found": 0, "missed": 0, "extra": 0}
    )
    labels = {i["label"] for i in detected} | {i["label"] for i in truth}
    for label in sorted(labels):
        det = [i["box_2d"] for i in detected if i["label"] == label]
        tru = [i["box_2d"] for i in truth if i["label"] == label]
        pairs = sorted(
            ((iou(d, t), di, ti) for di, d in enumerate(det) for ti, t in enumerate(tru)),
            reverse=True,
        )
        used_d, used_t = set(), set()
        for score, di, ti in pairs:
            if score >= MIN_IOU and di not in used_d and ti not in used_t:
                used_d.add(di)
                used_t.add(ti)
        result[label] = {
            "found": len(used_t),
            "missed": len(tru) - len(used_t),
            "extra": len(det) - len(used_d),
        }
    return dict(result)


def main() -> None:
    if len(sys.argv) != 3:
        sys.exit("Usage: uv run python tests/eval_scout.py <scout_id> <name>")
    scout_id, name = sys.argv[1:]
    scout_map = db.get_scout(scout_id)
    if scout_map is None:
        sys.exit(f"No ScoutMap with id {scout_id}.")
    truth_path = GROUND_TRUTH_DIR / f"{name}.json"
    if not truth_path.exists():
        sys.exit(f"Ground truth not found: {truth_path}")
    truth = json.loads(truth_path.read_text(encoding="utf-8"))["items"]

    result = compare(scout_map["items"], truth)
    print(f"ScoutMap {scout_id} ({scout_map['status']}) vs {name}")
    print(f"{'label':<18}{'found':>6}{'missed':>8}{'extra':>7}")
    totals = {"found": 0, "missed": 0, "extra": 0}
    for label, r in result.items():
        print(f"{label:<18}{r['found']:>6}{r['missed']:>8}{r['extra']:>7}")
        for k in totals:
            totals[k] += r[k]
    print(f"{'TOTAL':<18}{totals['found']:>6}{totals['missed']:>8}{totals['extra']:>7}")


if __name__ == "__main__":
    main()
