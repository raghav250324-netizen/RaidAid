"""Times one battle run and one village run through the real code, offline, and prints measured numbers.

What is real: the Base Scout pipeline, the validators, the scheduler, the LangGraph councils (with their SQLite checkpointer),
the attack-script derivation, events and database writes. What is not: the model. No recorded Gemini responses exist in this
repository and there is no key on this machine, so the model is replaced by the same instant, deterministic stub that
scripts/seed_qa.py and the tests use (REPLAY=1 is set so nothing can reach the network). These numbers therefore measure
OUR code. They say nothing about Gemini's latency.

Each repeat runs in a fresh process with a fresh temporary database. Usage (from backend/):
    uv run python ../scripts/profile_run.py [--repeats 5] [--json out.json]
"""

import argparse
import contextlib
import io
import json
import os
import runpy
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEED = ROOT / "scripts" / "seed_qa.py"


def child(out_file: str) -> None:
    os.environ["WAR_COUNCIL_DB"] = str(Path(tempfile.mkdtemp()) / "profile.db")
    os.environ["REPLAY"] = "1"
    sys.path.insert(0, str(ROOT / "backend"))
    from app import db  # noqa: PLC0415
    from app.agents import script as script_agent  # noqa: PLC0415
    from app.agents import scout as scout_agent  # noqa: PLC0415
    from app.council import graph  # noqa: PLC0415

    t: dict[str, float] = {}
    stats = {"connects": 0, "connect_s": 0.0}

    def timed(name_of, fn):
        def wrapper(*a, **k):
            t0 = time.perf_counter()
            try:
                return fn(*a, **k)
            finally:
                name = name_of(*a, **k)
                t[name] = t.get(name, 0.0) + time.perf_counter() - t0

        return wrapper

    original_connect = db.connect

    def counted_connect():
        t0 = time.perf_counter()
        conn = original_connect()
        stats["connects"] += 1
        stats["connect_s"] += time.perf_counter() - t0
        return conn

    db.connect = counted_connect
    scout_agent.run_scout = timed(lambda *a, **k: "scout", scout_agent.run_scout)
    script_agent.build_attack_script = timed(
        lambda *a, **k: "attack script", script_agent.build_attack_script
    )
    graph.run_graph = timed(
        lambda run_id, *a, **k: "village run" if "village" in run_id else "battle run",
        graph.run_graph,
    )

    t0 = time.perf_counter()
    with contextlib.redirect_stdout(io.StringIO()):
        runpy.run_path(str(SEED), run_name="__main__")
    t["whole seed"] = time.perf_counter() - t0
    with db.connect() as c:
        events = c.execute("SELECT COUNT(*) FROM events").fetchone()[0]
        battle_events = c.execute(
            "SELECT COUNT(*) FROM events WHERE run_id = 'qafixture01'"
        ).fetchone()[0]
    Path(out_file).write_text(
        json.dumps({"seconds": t, "db": stats, "events": events, "battle_events": battle_events}),
        encoding="utf-8",
    )


def micro() -> dict[str, float]:
    """Small measurements of the pieces the optimisations touch (milliseconds per call)."""
    os.environ["WAR_COUNCIL_DB"] = str(Path(tempfile.mkdtemp()) / "micro.db")
    sys.path.insert(0, str(ROOT / "backend"))
    from google import genai  # noqa: PLC0415

    from app import db  # noqa: PLC0415

    out: dict[str, float] = {}
    db.connect().close()
    n = 300
    t0 = time.perf_counter()
    for _ in range(n):
        db.connect().close()
    out["db.connect() ms"] = (time.perf_counter() - t0) / n * 1000
    for i in range(2000):  # 2000 events spread over 20 runs, like a long session
        db.add_event(f"run{i % 20}", "Base Scout", "message", "x", {})
    t0 = time.perf_counter()
    for _ in range(n):
        db.list_events("run7", 0)
    out["list_events() among 2000 events ms"] = (time.perf_counter() - t0) / n * 1000
    t0 = time.perf_counter()
    for _ in range(n):
        db.run_usage("run7")
    out["run_usage() ms"] = (time.perf_counter() - t0) / n * 1000
    t0 = time.perf_counter()
    for _ in range(20):
        genai.Client(api_key="x")
    out["genai.Client() build ms (what each live call paid before)"] = (time.perf_counter() - t0) / 20 * 1000
    from app import llm  # noqa: PLC0415

    if hasattr(llm, "_client"):  # the shared client: built on the first call, reused after
        llm._client("x", 1000)
        t0 = time.perf_counter()
        for _ in range(n):
            llm._client("x", 1000)
        out["llm._client() when already built ms"] = (time.perf_counter() - t0) / n * 1000
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeats", type=int, default=5)
    ap.add_argument("--json", default="")
    ap.add_argument("--child", default="")
    args = ap.parse_args()
    if args.child:
        child(args.child)
        return

    runs = []
    for i in range(args.repeats):
        f = Path(tempfile.mkdtemp()) / "r.json"
        subprocess.run([sys.executable, __file__, "--child", str(f)], check=True)
        runs.append(json.loads(f.read_text(encoding="utf-8")))
    result: dict = {"repeats": args.repeats, "stages": {}, "micro": micro()}
    for stage in ("scout", "battle run", "attack script", "village run", "whole seed"):
        xs = [r["seconds"][stage] for r in runs]
        result["stages"][stage] = {
            "median_s": statistics.median(xs),
            "min_s": min(xs),
            "max_s": max(xs),
        }
    result["db_connects_per_run"] = statistics.median(r["db"]["connects"] for r in runs)
    result["db_connect_total_s"] = statistics.median(r["db"]["connect_s"] for r in runs)
    result["events"] = runs[0]["events"]

    print(f"Profile, {args.repeats} fresh-process repeats, stubbed model (REPLAY=1)\n")
    print("| Stage | median s | min s | max s |\n|---|---|---|---|")
    for stage, v in result["stages"].items():
        print(f"| {stage} | {v['median_s']:.3f} | {v['min_s']:.3f} | {v['max_s']:.3f} |")
    print(
        f"\nDatabase: {result['db_connects_per_run']:.0f} connections per seeded session, "
        f"{result['db_connect_total_s']:.3f} s spent opening them (median); {result['events']} events written."
    )
    print("\n| Micro-measurement | per call |\n|---|---|")
    for k, v in result["micro"].items():
        print(f"| {k} | {v:.3f} |")
    if args.json:
        Path(args.json).write_text(json.dumps(result, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
