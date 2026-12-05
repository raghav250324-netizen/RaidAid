"""Attack Script loop: Strategist drafts -> code validates -> Critic reviews -> revise (at most twice), the same objection loop as the plan.
Runs in a worker thread (POST /runs/{id}/script) and writes its progress to the run and to the event feed."""

import json
import logging
from typing import Any

from app import db, llm
from app.agents.strategist import load_prompt, scout_view
from app.checks.script import (
    ScriptDraft,
    base_hull,
    derive_script,
    path_findings,
    side_scores,
    validate_script,
)
from app.config import settings
from app.council.state import Critique
from app.events import emit
from app.village import village_for_run

logger = logging.getLogger("war_council")
MAX_REVISIONS = 2
STRATEGIST, CRITIC, CODE = "Battle Strategist", "Critic", "Validator"


def _scout_for_script(scout_map: dict[str, Any]) -> dict[str, Any]:
    view = scout_view(scout_map)
    boxes = {i["id"]: i["box_2d"] for i in scout_map["items"]}
    view["items"] = [{**i, "box_2d": boxes[i["id"]]} for i in view["items"]]
    return view


def _blocking(errors: list[dict[str, Any]], objections: list[dict[str, Any]]) -> bool:
    return bool(errors) or any(o["severity"] in ("high", "medium") for o in objections)


def _review(
    data: dict[str, Any], previous: list[dict[str, Any]], round_: int, errors: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], str, bool, str]:
    if previous:
        data = {**data, "previous_objections": previous}
    critique, replayed = llm.generate(
        model=settings.text_model,
        prompt=load_prompt("critic_script") + "\n\nDATA:\n" + json.dumps(data, indent=1),
        schema=Critique,
    )
    objections = [
        {**o.model_dump(), "id": f"s{round_}-{n}"} for n, o in enumerate(critique.objections, 1)
    ]
    verdict = critique.verdict
    if verdict == "approve" and _blocking(errors, objections):
        verdict = "revise"  # code decides: a model cannot approve past a validator error or a serious objection
    return objections, verdict, replayed, critique.rationale.strip()


def build_attack_script(run_id: str) -> None:
    try:
        run = db.get_run(run_id)
        if run is None:
            raise llm.LLMError("This run no longer exists. Start a new battle run.")
        scout_map, village, plan = (
            db.get_scout(run["scout_id"]),
            village_for_run(run),
            run["plan"],
        )
        if scout_map is None or village is None:
            raise llm.LLMError(
                "The scout map or the village data is missing. Start a new battle run."
            )
        context = {
            "scout": _scout_for_script(scout_map),
            "base_hull": [[round(x), round(y)] for x, y in base_hull(scout_map)],
            "plan": plan,
            "village": {
                "units": village["units"],
                "heroes": [
                    {k: h[k] for k in ("name", "level", "upgrading")} for h in village["heroes"]
                ],
            },
            "entry_side_scores": side_scores(scout_map),
        }
        draft: ScriptDraft | None = None
        previous: list[dict[str, Any]] = []
        errors: list[dict[str, Any]] = []
        warnings: list[str] = []
        rounds: list[dict[str, Any]] = []
        for round_ in range(MAX_REVISIONS + 1):
            emit(
                run_id,
                STRATEGIST,
                "script_revise" if draft else "script_draft",
                "Revising the attack script..." if draft else "Writing the attack script...",
                {"round": round_},
            )
            data = {
                **context,
                **(
                    {
                        "previous_script": draft.model_dump(),
                        "validator_errors": errors,
                        "objections": previous,
                    }
                    if draft
                    else {}
                ),
            }
            new, _replayed = llm.generate(
                model=settings.text_model,
                prompt=load_prompt("strategist_script")
                + "\n\nDATA:\n"
                + json.dumps(data, indent=1),
                schema=ScriptDraft,
            )
            changed = [
                k
                for k in new.model_dump()
                if k != "answers"
                and draft is not None
                and new.model_dump()[k] != draft.model_dump()[k]
            ]
            draft = new
            errors, warnings = validate_script(
                draft, plan, village, scout_map, {o["id"] for o in previous}
            )
            emit(
                run_id,
                CODE,
                "validation",
                "Script passed all code checks."
                if not errors
                else f"{len(errors)} problem(s) found in the script.",
                {"errors": errors, "warnings": warnings},
            )
            review_data = {
                "scout": context["scout"],
                "plan": plan,
                "script": draft.model_dump(),
                "validator_errors": errors,
                "warnings": warnings,
            }
            try:  # the Critic also gets the pathing facts that code computed (trap zones are estimates, never seen in the screenshot)
                preview = derive_script(draft, plan, village, scout_map)
                review_data["trap_zones"] = [
                    {k: z[k] for k in ("id", "kind", "guess", "label")}
                    for z in preview["trap_zones"]
                ]
                review_data["path_findings"] = path_findings(preview, scout_map)
            except Exception:
                logger.exception("pathing facts for the script review could not be computed")
                warnings.append(
                    "Trap zones and pathing could not be computed for this draft, so the Critic reviewed without them."
                )
            objections, verdict, _, review_rationale = _review(
                review_data, previous, round_, errors
            )
            n = len(objections)
            emit(
                run_id,
                CRITIC,
                "verdict",
                f"Script verdict: {verdict} ({n} objection{'s' if n != 1 else ''}).",
                {"objections": objections, "verdict": verdict, "rationale": review_rationale},
            )
            rounds.append(
                {
                    "round": round_,
                    "errors": errors,
                    "objections": objections,
                    "verdict": verdict,
                    "changed_fields": changed,
                }
            )
            previous = objections
            if not _blocking(errors, objections) or verdict == "needs_human":
                break
        status = "accepted_with_issues" if _blocking(errors, previous) else "approved"
        if (
            draft is None
        ):  # the loop always runs at least once, so this only guards against a future edit
            raise RuntimeError("No attack script draft was written.")
        script = derive_script(draft, plan, village, scout_map)
        db.update_run(
            run_id,
            script=script,
            script_status=status,
            script_rounds=rounds,
            script_errors=errors,
            script_warnings=warnings,
            script_objections=previous,
            script_error=None,
        )
        emit(
            run_id,
            STRATEGIST,
            "script",
            f"Attack script ready: {len(script['waves'])} waves, {len(script['spells'])} spells, {len(script['heroes'])} heroes, {script['duration_s']} seconds."
            + (" Accepted with open issues." if status != "approved" else ""),
            {"status": status, "rationale": draft.rationale.strip()},
        )
    except llm.LLMError as e:
        stop = (
            {"budget_stop": {"kind": e.kind, "message": str(e)}}
            if isinstance(e, llm.BudgetError)
            else {}
        )
        db.update_run(run_id, script_status="failed", script_error=str(e), **stop)
        emit(run_id, "System", "budget_stop" if stop else "error", str(e), {})
    except Exception:
        logger.exception("attack script for run %s failed", run_id)
        db.update_run(
            run_id,
            script_status="failed",
            script_error="Something went wrong while writing the attack script. Please try again.",
        )
        emit(
            run_id,
            "System",
            "error",
            "Something went wrong while writing the attack script. Please try again.",
            {},
        )


def run_attack_script(run_id: str) -> None:
    """Background entry point: model calls made while writing the script are counted against the run's caps."""
    with llm.run_context(run_id):
        build_attack_script(run_id)
