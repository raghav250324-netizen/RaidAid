"""Pure code, no LLM: does this plan obey the player's rules (priority mode, heroes ready before war, call and token budgets)?
Each rule is reported as passed, blocked or unknown (or n/a when it does not apply). Computed on every read, so editing the rules updates it."""

from typing import Any

from app import rules as player_rules


def _rule(rule: str, label: str, status: str, detail: str) -> dict[str, Any]:
    return {"rule": rule, "label": label, "status": status, "detail": detail}


def check_run(  # noqa: PLR0913 - six distinct inputs of one pure computation; tests pass them by position
    run: dict[str, Any],
    village: dict[str, Any] | None,
    candidates: list[dict[str, Any]],
    rules: dict[str, Any],
    usage: dict[str, Any],
    calls_today: int,
) -> dict[str, Any]:
    out = []
    kind = run.get("kind", "battle")

    # 1. priority (offense / defense / balanced)
    mode = rules["priority_mode"]
    if kind != "village" or not run.get("ranking"):
        out.append(
            _rule(
                "priority",
                f"Priority: {mode}",
                "na",
                "Applies to village plans." if kind != "village" else "There is no ranking yet.",
            )
        )
    elif run.get("priority_source") == "file":
        out.append(
            _rule(
                "priority",
                f"Priority: {mode}",
                "na",
                "A custom priority list in knowledge/village_rules.json is used instead.",
            )
        )
    else:
        bad = player_rules.priority_violations(mode, run["ranking"], candidates)
        out.append(
            _rule(
                "priority",
                f"Priority: {mode}",
                "blocked" if bad else "passed",
                "; ".join(bad) if bad else f"The ranking follows the {mode} order.",
            )
        )

    # 2. heroes ready before war
    hours = rules["heroes_ready_hours_before_war"]
    label = f"Heroes ready {hours} h before war"
    if kind == "village":
        lock = next(
            (
                c
                for c in (run.get("schedule") or {}).get("rule_checks", [])
                if c["rule"] == "hero_lock"
            ),
            None,
        )
        if lock is None:
            out.append(_rule("heroes", label, "unknown", "There is no schedule yet."))
        else:
            out.append(
                _rule(
                    "heroes",
                    label,
                    {True: "passed", False: "blocked", None: "unknown"}[lock["ok"]],
                    lock["detail"],
                )
            )
    elif village is None:
        out.append(
            _rule(
                "heroes",
                label,
                "unknown",
                "The village data is missing, so hero availability is Unknown.",
            )
        )
    else:
        used = [h["hero"] for h in (run.get("plan") or {}).get("hero_timing", [])]
        state = {h["name"]: h.get("upgrading") for h in village["heroes"]}
        upgrading = [h for h in used if state.get(h) is True]
        unknown = [h for h in used if state.get(h) is None]
        if upgrading:
            out.append(
                _rule("heroes", label, "blocked", "Upgrading: " + ", ".join(upgrading) + ".")
            )
        elif unknown:
            out.append(
                _rule(
                    "heroes",
                    label,
                    "unknown",
                    "Whether these are upgrading is Unknown (no village export): "
                    + ", ".join(unknown)
                    + ".",
                )
            )
        else:
            out.append(
                _rule(
                    "heroes",
                    label,
                    "passed",
                    "No hero in the plan is upgrading." if used else "The plan uses no hero.",
                )
            )

    # 3. budgets
    calls, tokens = usage["live_calls"], usage["input_tokens"] + usage["output_tokens"]
    for rule, label, spent, limit, unit in (
        ("calls_run", "Model calls per run", calls, rules["max_calls_per_run"], "calls"),
        ("tokens_run", "Tokens per run", tokens, rules["max_tokens_per_run"], "tokens"),
        ("calls_day", "Model calls today", calls_today, rules["max_calls_per_day"], "calls"),
    ):
        out.append(
            _rule(
                rule,
                label,
                "blocked" if spent >= limit else "passed",
                f"{spent:,} of {limit:,} {unit} used.",
            )
        )

    statuses = {r["status"] for r in out}
    return {
        "status": "blocked"
        if "blocked" in statuses
        else "unknown"
        if "unknown" in statuses
        else "passed",
        "rules": out,
    }
