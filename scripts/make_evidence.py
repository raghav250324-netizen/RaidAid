"""Writes docs/EVIDENCE.md from measured files only: demo_pack/benchmark.json and the SQLite database (read-only).
Nothing here is typed in. A table whose data is missing says "not measured yet" and gives the command that measures it.

Usage (from backend/):
  uv run python ../scripts/make_evidence.py                 (reads backend/war_council.db)
  uv run python ../scripts/make_evidence.py --db ..\\qa\\qa.db  (another database, for example the QA fixture)
The database holds whatever runs were made in it. Replay and live runs are labelled in every table."""
import argparse
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app import rules as player_rules  # noqa: E402
from app.checks.rules_check import check_run  # noqa: E402
from app.checks.schedule import build_candidates  # noqa: E402

BENCHMARK_FILE = ROOT / "demo_pack" / "benchmark.json"
DEFAULT_DB = ROOT / "backend" / "war_council.db"
OUT_FILE = ROOT / "docs" / "EVIDENCE.md"

CMD_BENCHMARK = "cd backend; uv run python ../scripts/benchmark.py --village ../demo_pack/exports/village.json"
CMD_RUNS = "start the app (./start.ps1), make a battle plan in the War Room, then: cd backend; uv run python ../scripts/make_evidence.py"
CMD_OUTCOME = "record an attack outcome on a finished run in the War Room (lessons are written from outcomes), then rerun: cd backend; uv run python ../scripts/make_evidence.py"
MAX_ROWS = 25  # per-run tables show the newest runs only; the totals row covers all of them


# ---------- formatting ----------

def cell(v) -> str:
    return "n/a" if v is None else str(v).replace("|", "\\|").replace("\n", " ")


def ratio(v) -> str:
    return "n/a" if v is None else f"{v:.2f}"


def table(headers: list[str], rows: list[list]) -> list[str]:
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    out += ["| " + " | ".join(cell(c) for c in row) + " |" for row in rows]
    return out


def section(title: str, source: str, generated: str, body: list[str], note: str = "") -> list[str]:
    out = [f"## {title}", "", f"Source: {source}. Generated: {generated}.", ""]
    if note:
        out += [note, ""]
    return out + body + [""]


def missing(what: str, command: str) -> list[str]:
    return [f"**not measured yet** ({what}). To measure it: `{command}`"]


# ---------- data ----------

def load_benchmark(path: Path = BENCHMARK_FILE) -> dict | None:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return None


def open_db(path: Path) -> sqlite3.Connection | None:
    if not path.exists():
        return None
    conn = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)  # read-only: this script never changes the database
    return conn


def query(conn: sqlite3.Connection | None, sql: str, args: tuple = ()) -> list[tuple] | None:
    """Rows, or None when the database or the table does not exist."""
    if conn is None:
        return None
    try:
        return conn.execute(sql, args).fetchall()
    except sqlite3.OperationalError:
        return None


def load_runs(conn) -> list[dict] | None:
    rows = query(conn, "SELECT id, data, created_at FROM runs ORDER BY created_at, rowid")
    if not rows:
        return None
    return [{**json.loads(data), "id": rid, "created_at": created} for rid, data, created in rows]


def mode_of(run: dict) -> str:
    return "Replay" if run.get("replayed") else "Not replay"  # "replayed" is set when every model call of the run came from a recording


# ---------- tables ----------

def scout_accuracy(bench: dict | None) -> list[str]:
    src = "demo_pack/benchmark.json (summary.pipeline.detection)"
    gen = bench["generated_at"] if bench else "never"
    pipe = (bench or {}).get("summary", {}).get("pipeline")
    if not pipe:
        return section("Scout accuracy per label", src, gen, missing("no benchmark has been run, or it has no pipeline result", CMD_BENCHMARK))
    det = pipe["detection"]
    rows = [[label, m["found"], m["missed"], m["extra"], ratio(m["precision"]), ratio(m["recall"])] for label, m in det["per_label"].items()]
    t = det["total"]
    rows.append(["**all labels**", t["found"], t["missed"], t["extra"], ratio(t["precision"]), ratio(t["recall"])])
    note = (f"Mode: {bench['mode']}{' (Replay data)' if bench['mode'] == 'replay' else ''}. Images: {pipe['images']}. "
            "A detection counts as found when it has the same label and its box overlaps the ground-truth box (same rule as backend/tests/eval_scout.py). "
            "Precision = found / (found + extra); recall = found / (found + missed); n/a means there was nothing to divide by.")
    return section("Scout accuracy per label", src, gen, table(["Label", "Found", "Missed", "Extra", "Precision", "Recall"], rows), note)


def baseline_vs_pipeline(bench: dict | None) -> list[str]:
    src = "demo_pack/benchmark.json (summary and images)"
    gen = bench["generated_at"] if bench else "never"
    summary = (bench or {}).get("summary", {})
    if not summary:
        return section("Baseline vs pipeline", src, gen, missing("no benchmark has been run", CMD_BENCHMARK))
    rows = []
    for name, s in summary.items():
        t, u = s["detection"]["total"], s["usage"]
        rows.append([name, s["images"], ratio(t["precision"]), ratio(t["recall"]), s["latency_s"], u["live_calls"], u["replayed_calls"],
                     u["input_tokens"], u["output_tokens"], s["plans"], s["validator_errors"] if s["plans"] else "n/a"])
    body = table(["Approach", "Images", "Precision", "Recall", "Total latency (s)", "Live calls", "Replayed calls", "Input tokens", "Output tokens",
                  "Plans", "Validator errors left in plans"], rows)
    per_image = []
    for img in bench["images"]:
        for name, r in img["approaches"].items():
            if "error" in r:
                per_image.append([img["name"], name, "error", r["error"], "", ""])
                continue
            t, plan = r["detection"]["total"], r.get("plan")
            per_image.append([img["name"], name, ratio(t["precision"]), ratio(t["recall"]), r["latency_s"],
                              (plan or {}).get("validator_errors", "n/a") if plan else "n/a"])
    body += ["", "Per image:", ""] + table(["Image", "Approach", "Precision", "Recall", "Latency (s)", "Validator errors in final plan"], per_image)
    if bench.get("skipped"):
        body += ["", "Skipped screenshots: " + "; ".join(f"{s['name']} ({s['reason']})" for s in bench["skipped"])]
    note = (f"Mode: {bench['mode']}{' (Replay data)' if bench['mode'] == 'replay' else ''}. Village source: {bench.get('village_source')}. "
            f"{bench.get('note', '')} Baseline = one vision prompt for defenses and a plan. Pipeline = Base Scout + code validators + Critic loop.")
    return section("Baseline vs pipeline", src, gen, body, note)


def calls_and_tokens(conn, runs: list[dict] | None, now: str) -> list[str]:
    src = "SQLite table model_calls (and runs for labels)"
    rows = query(conn, "SELECT run_id, SUM(replayed = 0), SUM(replayed = 1), COALESCE(SUM(CASE WHEN replayed = 0 THEN input_tokens END), 0), "
                       "COALESCE(SUM(CASE WHEN replayed = 0 THEN output_tokens END), 0) FROM model_calls GROUP BY run_id ORDER BY MIN(id)")
    if not rows:
        return section("Model calls and tokens per run", src, now, missing("no model calls are logged in the database", CMD_RUNS))
    info = {r["id"]: r for r in runs or []}
    shown = rows[-MAX_ROWS:]
    body_rows = []
    for rid, live, replayed, tin, tout in shown:
        run = info.get(rid)
        label = (f"{run.get('kind', 'battle')} / {run.get('status')} / {mode_of(run)}" if run else "not attached to a run (for example a scout read)")
        body_rows.append([rid or "(none)", label, live, replayed, tin, tout])
    totals = [sum(r[i] for r in rows) for i in (1, 2, 3, 4)]
    body_rows.append(["**all rows**", f"{len(rows)} run group(s)", *totals])
    note = ("Tokens are counted for live calls only; a replayed call costs no tokens. "
            + (f"Showing the newest {MAX_ROWS} of {len(rows)} groups; the last row totals all of them." if len(rows) > MAX_ROWS else ""))
    return section("Model calls and tokens per run", src, now,
                   table(["Run", "Kind / status / mode", "Live calls", "Replayed calls", "Input tokens", "Output tokens"], body_rows), note)


def battle_loop(conn, runs: list[dict] | None) -> dict:
    """For every battle run: the Critic's blocking objections per round, what changed in the next plan, and validator repairs."""
    out = []
    for run in runs or []:
        if run.get("kind", "battle") != "battle":
            continue
        events = query(conn, "SELECT type, data FROM events WHERE run_id = ? ORDER BY id", (run["id"],)) or []
        plans = query(conn, "SELECT round, data FROM plans WHERE run_id = ? ORDER BY id", (run["id"],)) or []
        by_round = {r: json.loads(d) for r, d in plans}
        rounds, validations = {}, []
        current = None
        for type_, raw in events:
            data = json.loads(raw)
            if type_ in ("draft", "revise"):
                current = data["round"]
            elif type_ == "validation":
                validations.append(data["errors"])
            elif type_ == "verdict" and current is not None:
                rounds[current] = [o for o in data["objections"] if o["severity"] in ("high", "medium")]
        changes = []  # (round the objection was raised in, objection, did the next plan change that field?)
        for r, objections in sorted(rounds.items()):
            before, after = by_round.get(r), by_round.get(r + 1)
            if before is None or after is None:
                continue
            for o in objections:
                changes.append((r, o, o["target_field"] != "answers" and before.get(o["target_field"]) != after.get(o["target_field"])))
        first = {(e["field"], e["text"]) for e in validations[0]} if validations else set()
        final = {(e["field"], e["text"]) for e in run.get("validator_errors", [])}
        out.append({"run": run, "rounds": len(by_round), "changes": changes, "had_validation": bool(validations),
                    "first_errors": len(first), "final_errors": len(final), "repaired": len(first - final)})
    return {"runs": out}


def objections_table(loop: dict, runs, now: str) -> list[str]:
    src = "SQLite tables events and plans (Critic verdict events, saved plans per round)"
    rows = [r for r in loop["runs"] if r["rounds"] > 0]
    if not rows:
        return section("Objections that changed a plan", src, now, missing("no battle run with a saved plan", CMD_RUNS))
    body = []
    for r in rows[-MAX_ROWS:]:
        ch = r["changes"]
        body.append([r["run"]["id"], mode_of(r["run"]), r["run"].get("status"), r["rounds"], len(ch), sum(1 for _, _, changed in ch if changed),
                     ", ".join(sorted({o["target_field"] for _, o, changed in ch if changed})) or "none"])
    total, changed = sum(len(r["changes"]) for r in rows), sum(1 for r in rows for _, _, c in r["changes"] if c)
    body.append(["**all battle runs**", "", "", sum(r["rounds"] for r in rows), total, changed, ""])
    note = ("A high or medium objection is counted as changing the plan when the Strategist's next draft has a different value in the field the objection targets. "
            "That shows the plan moved after the objection, not that the objection was right. Village runs are not counted here.")
    return section("Objections that changed a plan", src, now,
                   table(["Run", "Mode", "Status", "Plan rounds saved", "Blocking objections followed by a revision", "Of those, changed their target field", "Fields changed"], body), note)


def repairs_table(loop: dict, now: str) -> list[str]:
    src = "SQLite tables events (first code-validation result) and runs (final validator errors)"
    rows = [r for r in loop["runs"] if r["had_validation"]]
    if not rows:
        return section("Validator repairs", src, now, missing("no battle run has been validated", CMD_RUNS))
    body = [[r["run"]["id"], mode_of(r["run"]), r["run"].get("status"), r["first_errors"], r["final_errors"], r["repaired"]] for r in rows[-MAX_ROWS:]]
    body.append(["**all battle runs**", "", "", sum(r["first_errors"] for r in rows), sum(r["final_errors"] for r in rows), sum(r["repaired"] for r in rows)])
    note = "Repaired = a problem the code checks found in the first draft that is gone from the final plan. The checks are code (backend/app/checks/army.py), not a model."
    return section("Validator repairs", src, now, table(["Run", "Mode", "Status", "Problems in first draft", "Problems left in final plan", "Repaired"], body), note)


def rules_table(conn, runs: list[dict] | None, now: str) -> list[str]:
    src = "SQLite tables runs, village_states, model_calls, evaluated by backend/app/checks/rules_check.py"
    if not runs:
        return section("Rule checks passed and blocked", src, now, missing("no runs in the database", CMD_RUNS))
    rules_now = player_rules.load()
    today = now[:10]
    calls_today = (query(conn, "SELECT COUNT(*) FROM model_calls WHERE day = ? AND replayed = 0", (today,)) or [(0,)])[0][0]
    counts: dict[str, dict[str, int]] = {}
    overall = {"passed": 0, "blocked": 0, "unknown": 0}
    for run in runs:
        tag = run.get("player_tag")
        v = query(conn, "SELECT data FROM village_states WHERE player_tag = ? ORDER BY id DESC LIMIT 1", (tag,)) if tag else None
        village = json.loads(v[0][0]) if v else None
        u = query(conn, "SELECT COALESCE(SUM(replayed = 0), 0), COALESCE(SUM(CASE WHEN replayed = 0 THEN input_tokens END), 0), "
                        "COALESCE(SUM(CASE WHEN replayed = 0 THEN output_tokens END), 0) FROM model_calls WHERE run_id = ?", (run["id"],))[0]
        usage = {"live_calls": u[0], "input_tokens": u[1], "output_tokens": u[2]}
        candidates = build_candidates(village) if village and run.get("kind") == "village" else []
        result = check_run(run, village, candidates, rules_now, usage, calls_today)
        overall[result["status"]] += 1
        for r in result["rules"]:
            counts.setdefault(r["rule"], {}).setdefault(r["status"], 0)
            counts[r["rule"]][r["status"]] += 1
    names = {"priority": "Priority mode", "heroes": "Heroes ready before war", "calls_run": "Model calls per run",
             "tokens_run": "Tokens per run", "calls_day": "Model calls today"}
    body = [[names.get(k, k), c.get("passed", 0), c.get("blocked", 0), c.get("unknown", 0), c.get("na", 0)] for k, c in counts.items()]
    body.append(["**runs, overall**", overall["passed"], overall["blocked"], overall["unknown"], "n/a"])
    note = (f"Runs checked: {len(runs)}. The rules are evaluated now against the rules currently saved in knowledge/rules.json "
            "(the app does the same on every read), so editing the rules changes these counts. Unknown means the data needed to decide was missing; n/a means the rule does not apply to that kind of run.")
    return section("Rule checks passed and blocked", src, now, table(["Rule", "Passed", "Blocked", "Unknown", "Not applicable"], body), note)


def memory_table(conn, runs, now: str) -> list[str]:
    src = "SQLite tables lessons, outcomes and events (memory events)"
    lessons = query(conn, "SELECT COUNT(*) FROM lessons")
    outcomes = query(conn, "SELECT COUNT(*) FROM outcomes")
    if lessons is None or outcomes is None:
        return section("Memory: lessons and outcomes", src, now, missing("no outcome has ever been recorded, so the memory tables do not exist", CMD_OUTCOME))
    used = query(conn, "SELECT COUNT(DISTINCT run_id) FROM events WHERE type = 'memory'")[0][0]
    body = table(["Measure", "Count"], [["Attack outcomes recorded", outcomes[0][0]], ["Lessons stored", lessons[0][0]], ["Runs that used at least one lesson", used]])
    if lessons[0][0] == 0:
        body += ["", "No lessons are stored yet: " + missing("no attack outcome has produced a lesson", CMD_OUTCOME)[0]]
    return section("Memory: lessons and outcomes", src, now, body)


# ---------- main ----------

def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--db", type=Path, default=DEFAULT_DB, help="SQLite database to read (default: backend/war_council.db)")
    p.add_argument("--benchmark", type=Path, default=BENCHMARK_FILE, help="benchmark file to read (default: demo_pack/benchmark.json)")
    p.add_argument("--out", type=Path, default=OUT_FILE, help="where to write the report (default: docs/EVIDENCE.md)")
    args = p.parse_args()

    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    bench = load_benchmark(args.benchmark)
    conn = open_db(args.db)
    runs = load_runs(conn)
    loop = battle_loop(conn, runs)
    db_label = args.db.name if conn else f"{args.db.name} (not found)"

    lines = [
        "# Evidence", "",
        f"Generated by `scripts/make_evidence.py` at {now}. Do not edit by hand: rerun `cd backend; uv run python ../scripts/make_evidence.py`.",
        "",
        f"Inputs: `demo_pack/benchmark.json` ({'found, generated ' + bench['generated_at'] if bench else 'not found'}) and SQLite database `{db_label}` "
        f"({len(runs) if runs else 0} run(s)). Every number below was read from those files; none is typed in. "
        "Replay data is labelled Replay. A database used for development may contain runs made with stubbed or test input; read the Mode column.",
        "",
    ]
    lines += scout_accuracy(bench)
    lines += baseline_vs_pipeline(bench)
    lines += calls_and_tokens(conn, runs, now)
    lines += objections_table(loop, runs, now)
    lines += repairs_table(loop, now)
    lines += rules_table(conn, runs, now)
    lines += memory_table(conn, runs, now)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8", newline="\n")
    print(f"Wrote {args.out}")
    print(f"  benchmark.json: {'found' if bench else 'missing'}   database: {'found' if conn else 'missing'}   runs: {len(runs) if runs else 0}")


if __name__ == "__main__":
    main()
