"""Judge view numbers. For each screenshot that has ground truth, run
  (a) a baseline: ONE vision prompt that asks for the defenses and an attack plan, and
  (b) our pipeline: Base Scout + code validators + Critic loop (the real LangGraph council).
Everything saved is measured here (counts, seconds, model calls, tokens); nothing is typed in.
Run it with:  cd backend; uv run python ../scripts/benchmark.py"""

import itertools
import json
import tempfile
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from app import db, llm
from app.agents.scout import ALLOWED_LABELS, DetectedItem, run_scout
from app.agents.strategist import load_strategies
from app.checks.army import validate_plan
from app.checks.scout_counts import build_scout_view
from app.config import BENCHMARK_FILE, DEMO_PACK, settings
from app.council.graph import run_graph
from app.council.state import Plan
from tests.eval_scout import (
    compare,
)  # same matching rule as the scout evaluation (same label, boxes overlap)

IMAGE_TYPES = (".png", ".jpg", ".jpeg")
ARMY_FIELDS = {"army", "spells", "siege_machine", "clan_castle_request", "hero_timing"}


class BaselineResult(BaseModel):
    items: list[DetectedItem]
    plan: Plan


# ---------- pure metrics ----------


def _pr(found: int, missed: int, extra: int) -> dict[str, Any]:
    return {
        "found": found,
        "missed": missed,
        "extra": extra,
        "precision": found / (found + extra) if found + extra else None,
        "recall": found / (found + missed) if found + missed else None,
    }


def detection_metrics(
    detected: list[dict[str, Any]], truth: list[dict[str, Any]]
) -> dict[str, Any]:
    """Per label and in total: found, missed, extra, precision, recall (None = nothing to divide by)."""
    per = {
        label: _pr(r["found"], r["missed"], r["extra"])
        for label, r in compare(detected, truth).items()
    }
    return {
        "per_label": per,
        "total": _pr(*(sum(r[k] for r in per.values()) for k in ("found", "missed", "extra"))),
    }


def categorize_errors(errors: list[dict[str, Any]]) -> dict[str, Any]:
    """illegal_army = units/heroes the player cannot use; missing_targets = box ids not on the map."""
    out = {"illegal_army": 0, "missing_targets": 0, "entry_side": 0, "other": 0}
    for e in errors:
        if e["field"] in ARMY_FIELDS:
            out["illegal_army"] += 1
        elif "does not exist" in e["text"]:
            out["missing_targets"] += 1
        elif e["field"] == "entry_side":
            out["entry_side"] += 1
        else:
            out["other"] += 1
    return out


def _snapshot() -> dict[str, Any]:
    return dict(llm.usage)


def _usage_since(before: dict[str, Any]) -> dict[str, Any]:
    d = {k: llm.usage[k] - before[k] for k in before}
    return {
        "live_calls": d["live_calls"],
        "replayed_calls": d["replayed_calls"],
        "input_tokens": d["input_tokens"],
        "output_tokens": d["output_tokens"],
    }


@contextmanager
def temp_db() -> Iterator[None]:
    """The pipeline runs the real council, which stores runs in SQLite: use a throwaway file so the app's database stays clean."""
    old = db.DB_PATH
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        db.DB_PATH = Path(tmp) / "benchmark.db"
        previous = db.use_storage(db.local_sqlite())  # even when DATABASE_URL points at Postgres
        try:
            yield
        finally:
            db.use_storage(previous)
            db.DB_PATH = old


# ---------- the two approaches ----------


def _baseline_prompt(village: dict[str, Any] | None) -> str:
    text = (
        "You are looking at a Clash of Clans war-scout screenshot of an enemy base.\n"
        "1. List the key defenses you can clearly see, only from: "
        + ", ".join(ALLOWED_LABELS)
        + ". For each give id, label, "
        "box_2d [ymin, xmin, ymax, xmax] on a 0-1000 scale, and confidence 0-1. Include the Town Hall.\n"
        "2. Write an attack plan against this base: army, spells, siege_machine, clan_castle_request, entry_side (12, 3, 6 or 9), "
        "funnel_targets, spell_placements and steps (box_id must be one of your own ids), hero_timing. Leave answers empty.\n"
    )
    if village:
        text += (
            "The attacker owns only these units and heroes:\n"
            + json.dumps({"units": village["units"], "heroes": village["heroes"]})
            + "\n"
        )
    return text


def run_baseline(
    image: bytes, truth_items: list[dict[str, Any]], village: dict[str, Any] | None
) -> dict[str, Any]:
    before, t0 = _snapshot(), time.perf_counter()
    result, replayed = llm.generate(
        model=settings.vision_model,
        prompt=_baseline_prompt(village),
        schema=BaselineResult,
        image=image,
    )
    latency = time.perf_counter() - t0
    view = build_scout_view([i.model_dump() for i in result.items], ALLOWED_LABELS, 0)
    out = {
        "detection": detection_metrics(view["items"], truth_items),
        "latency_s": round(latency, 3),
        "usage": _usage_since(before),
        "replayed": replayed,
    }
    if village:
        # The baseline has no Scout step, so it has no entry zones: that error is counted in its own bucket, not as an army error.
        scout_map = {"items": view["items"], "side_counts": view["side_counts"], "weak_points": []}
        errors, warnings = validate_plan(result.plan.model_dump(), village, scout_map)
        out["plan"] = {
            "validator_errors": len(errors),
            "by_category": categorize_errors(errors),
            "errors": errors,
            "warnings": warnings,
        }
    else:
        out["plan"] = None
    return out


def _loop_log(run_id: str) -> list[dict[str, Any]]:
    """The Critic loop, round by round: validator errors, objections, and which plan fields changed."""
    rounds, plans = [], db.list_plans(run_id)
    for ev in db.list_events(run_id):
        if ev["type"] in ("draft", "revise"):
            rounds.append(
                {
                    "round": ev["data"]["round"],
                    "errors": [],
                    "objections": [],
                    "verdict": None,
                    "changed_fields": [],
                }
            )
        elif ev["type"] == "validation" and rounds:
            rounds[-1]["errors"] = ev["data"]["errors"]
        elif ev["type"] == "verdict" and rounds:
            rounds[-1]["objections"] = ev["data"]["objections"]
            rounds[-1]["verdict"] = ev["data"]["verdict"]
    by_round = {p["round"]: p["plan"] for p in plans}
    for prev, cur in itertools.pairwise(rounds):
        a, b = by_round.get(prev["round"]), by_round.get(cur["round"])
        if a and b:
            cur["changed_fields"] = [k for k in b if k != "answers" and a.get(k) != b.get(k)]
    return rounds


def run_council(scout_map: dict[str, Any], village: dict[str, Any]) -> dict[str, Any]:
    """Run the real strategist -> validate -> critic graph in a throwaway database."""
    with temp_db():
        run = db.create_run(
            {
                "id": uuid.uuid4().hex[:12],
                "scout_id": scout_map["id"],
                "player_tag": village["player_tag"],
                "player_name": village["name"],
                "town_hall": village["town_hall"],
                "status": "running",
                "round": 0,
                "kind": "battle",
            }
        )
        state = {
            "run_id": run["id"],
            "scout_map": scout_map,
            "village": village,
            "strategies": load_strategies(),
            "lessons": [],
            "round": 0,
            "live_calls": 0,
            "validator_errors": [],
            "warnings": [],
            "objections": [],
        }
        run_graph(run["id"], state)
        final = db.get_run(run["id"])
        rounds = _loop_log(run["id"])
    if (
        final is None
    ):  # the run was created above, so this only guards against a broken temporary database
        raise RuntimeError("The benchmark run is missing from its temporary database.")
    first = {(e["field"], e["text"]) for e in (rounds[0]["errors"] if rounds else [])}
    last = {(e["field"], e["text"]) for e in final.get("validator_errors", [])}
    return {
        "status": final["status"],
        "rounds": rounds,
        "error": final.get("error"),
        "first_draft_errors": categorize_errors(rounds[0]["errors"]) if rounds else None,
        "final_errors": len(final.get("validator_errors", [])),
        "validator_repairs": len(
            first - last
        ),  # errors in the first draft that were gone from the final plan
        "open_objections": [
            o for o in final.get("objections", []) if o["severity"] in ("high", "medium")
        ],
    }


def run_pipeline(
    image: bytes, town_hall: int, truth_items: list[dict[str, Any]], village: dict[str, Any] | None
) -> dict[str, Any]:
    before, t0 = _snapshot(), time.perf_counter()
    scout_map = run_scout(image, town_hall)
    scout_s = time.perf_counter() - t0
    scout_map = {**scout_map, "id": uuid.uuid4().hex[:12], "status": "confirmed"}
    out: dict[str, Any] = {
        "detection": detection_metrics(scout_map["items"], truth_items),
        "scout_latency_s": round(scout_s, 3),
        "plan": None,
    }
    if village:
        t1 = time.perf_counter()
        council = run_council(scout_map, village)
        out["council_latency_s"] = round(time.perf_counter() - t1, 3)
        out["plan"] = {"validator_errors": council["final_errors"], **council}
    out["latency_s"] = round(time.perf_counter() - t0, 3)
    out["usage"] = _usage_since(before)
    out["replayed"] = out["usage"]["live_calls"] == 0 and out["usage"]["replayed_calls"] > 0
    return out


# ---------- the whole benchmark ----------


def _sum_detection(runs: list[dict[str, Any]]) -> dict[str, Any]:
    per: dict[str, list[int]] = {}
    for r in runs:
        for label, m in r["detection"]["per_label"].items():
            acc = per.setdefault(label, [0, 0, 0])
            acc[0] += m["found"]
            acc[1] += m["missed"]
            acc[2] += m["extra"]
    per_label = {label: _pr(*v) for label, v in sorted(per.items())}
    return {
        "per_label": per_label,
        "total": _pr(*(sum(v[i] for v in per.values()) for i in range(3))),
    }


def summarize(approach_runs: list[dict[str, Any]]) -> dict[str, Any]:
    usage = {
        k: sum(r["usage"][k] for r in approach_runs)
        for k in ("live_calls", "replayed_calls", "input_tokens", "output_tokens")
    }
    plans = [r["plan"] for r in approach_runs if r.get("plan")]
    return {
        "images": len(approach_runs),
        "detection": _sum_detection(approach_runs),
        "latency_s": round(sum(r["latency_s"] for r in approach_runs), 3),
        "usage": usage,
        "plans": len(plans),
        "validator_errors": sum(p["validator_errors"] for p in plans),
    }


def run_benchmark(
    demo_pack: Path = DEMO_PACK,
    village: dict[str, Any] | None = None,
    default_town_hall: int | None = None,
    extra_approaches: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """extra_approaches: {name: fn(image, town_hall, truth_items, village) -> result dict}, for additional scouts (e.g. Roboflow)."""
    approaches = {
        "baseline": lambda img, th, truth, v: run_baseline(img, truth, v),
        "pipeline": run_pipeline,
        **(extra_approaches or {}),
    }
    from app.routes.scout import _prepare_image  # same resize/JPEG step as POST /scout

    images, skipped = [], []
    for path in sorted((demo_pack / "screenshots").glob("*")):
        if path.suffix.lower() not in IMAGE_TYPES:
            continue
        truth_path = demo_pack / "ground_truth" / f"{path.stem}.json"
        if not truth_path.exists():
            skipped.append(
                {
                    "name": path.name,
                    "reason": f"no matching demo_pack/ground_truth/{path.stem}.json",
                }
            )
            continue
        truth = json.loads(truth_path.read_text(encoding="utf-8"))
        town_hall = truth.get("town_hall") or default_town_hall
        if not town_hall:
            skipped.append(
                {
                    "name": path.name,
                    "reason": 'ground truth has no "town_hall" and --town-hall was not given',
                }
            )
            continue
        image, size = _prepare_image(path.read_bytes())
        entry: dict[str, Any] = {
            "name": path.stem,
            "town_hall": town_hall,
            "truth_items": len(truth["items"]),
            "image_size": size,
            "approaches": {},
        }
        for name, fn in approaches.items():
            try:
                entry["approaches"][name] = fn(image, town_hall, truth["items"], village)
            except llm.LLMError as e:
                entry["approaches"][name] = {"error": str(e)}
        images.append(entry)

    def ok(name: str) -> list[dict[str, Any]]:
        return [
            i["approaches"][name] for i in images if "detection" in i["approaches"].get(name, {})
        ]

    result = {
        "generated_at": datetime.now(UTC).isoformat(),
        "mode": "replay" if settings.replay else "live",
        "note": "Tokens are only counted for live model calls; replayed calls cost no tokens and their latency is not a model latency.",
        "village_source": "provided"
        if village
        else "none (plans were not generated, only detection was measured)",
        "images": images,
        "skipped": skipped,
        "summary": {name: summarize(ok(name)) for name in approaches if ok(name)},
    }
    (demo_pack / BENCHMARK_FILE.name).write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result
