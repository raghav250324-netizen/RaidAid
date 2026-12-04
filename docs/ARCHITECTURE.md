# Architecture

RaidAid ("War Council") is a FastAPI backend with a LangGraph council, SQLite storage, and a React War Room.
One rule runs through it: **code decides what is possible, agents decide what is best.** Validators, the scheduler, the risk score,
the rules check and the budget caps never call a model.

## Diagram

```
  war-scout screenshot / live capture                 village export + official API (coc.py)
              |                                                       |
              v                                                       v
   POST /scout  (validate image, resize, cache by image hash + Town Hall)      fetch_village_state
              |                                                       |
              v                                                       |
     Base Scout (vision model)  -->  scout_counts (code): clean boxes,         |
     reads defenses + weak points     count flags, defenses by side             |
              |                                                       |
              v                                                       |
     Scout Review: human confirms the map  <-- the only way a map enters a run  |
              |                                                       |
              +----------------------+--------------------------------+
                                     v
                  +------------------+-------------------+
                  |        LangGraph council (SQLite checkpointer)     |
                  |                                                    |
   BATTLE:  Battle Strategist -> validate (code) -> Critic -+-> briefing -> approved / accepted_with_issues
            ^                                               |
            +------------- revise (max 2 rounds) <----------+-> escalate -> human: accept | reject
                                                                          |
   VILLAGE: Village Optimizer -> schedule + validate (code) -> Critic -> same loop
                  |                                                    |
                  +------------------+-------------------+
                                     |
        every node emits an event (run_id, agent, type, text, data) --> SQLite --> /ws --> War Room feed
                                     |
   every model call goes through app/llm.py:  caps -> replay lookup -> Gemini -> usage log (model_calls)
```

## Agents

| Role (problem statement) | In the UI and code | Module | What it does | What code does around it |
|---|---|---|---|---|
| Scout Agent | Base Scout | `backend/app/agents/scout.py` | Reads the screenshot: key defenses with boxes, then weak points and entry zones | `checks/scout_counts.py` cleans boxes, flags counts above the Town Hall limit, groups defenses by side |
| Battle Tactician | Battle Strategist | `backend/app/agents/strategist.py` | Drafts and revises the attack plan; answers each objection by id | `checks/army.py` validates it; `checks/script.py` builds the timed Attack Script; `checks/traps.py` and `checks/overlays.py` estimate trap zones and ranges |
| Chief Reviewer | Critic / Chief Reviewer | `backend/app/agents/critic.py` | Objects (severity + target field), gives a verdict, writes the 5-line briefing and the lesson after an outcome | `checks/risk.py` scores risk from the plan and objections |
| Upgrade & Economy Agent | Village Optimizer | `backend/app/agents/village_optimizer.py` | Ranks upgrade candidates | `checks/schedule.py` schedules builders, lab and heroes around war windows with game-data costs and times |

`agents/script.py` (the Attack Script) runs the same draft, validate, Critic, revise loop. `agents/roast.py` (Roast My Base) has the Critic suggest defense moves, and code drops any that cite a box not on the map.

## Graph flow

Defined in `backend/app/council/graph.py` (battle) and `backend/app/council/village_graph.py` (village).

1. The Strategist (or Optimizer) drafts. The plan is saved per round in the `plans` table.
2. A code validator checks it. From round 1 on, every earlier objection must be answered by id, or that is a validator error.
3. The Critic returns objections and a verdict (`approve`, `revise`, `needs_human`).
4. If a validator error or a high or medium objection remains: revise (at most `MAX_ROUNDS = 2`), then escalate to the human.
5. The human accepts (status `accepted_with_issues`) or rejects. With nothing blocking, the briefing is written and the status is `approved`.
6. Any node can be paused (`POST /runs/{id}/pause`); a paused run resumes from the same node. The village tab shows nothing until the run is approved or accepted.

## Validators and checks (no model calls)

All in `backend/app/checks/`: `army.py` (owned and unlocked units, capacity, box ids, entry side, step order), `schedule.py` (builders, lab, heroes, rules),
`conflicts.py` (upgrade vs battle plan), `rules_check.py` (the player's rules), `risk.py` (a heuristic risk score, not a win probability),
`traps.py` (estimated trap zones), `overlays.py` (range rings, spell spots), `script.py` (timed script), `callouts.py` (what to notice first), `vulnerability.py`.

## Memory

`backend/app/memory.py`. After you record an attack outcome (stars and destruction, typed or read from the war), the Critic writes a one-line lesson,
stored in the `lessons` table with its `outcome_id`. New runs at the same Town Hall are given the newest three lessons, and the feed says
"Memory: lesson #id" for the ones used. No outcome means no lessons.

## Budget caps

`backend/app/llm.py` is the only place that calls a model. Before a live call it checks, in order: server-wide `MAX_CALLS` (50 per server process),
then the player's rules in `knowledge/rules.json`: calls per day (default 300), calls per run (default 30), tokens per run (default 300,000).
A cap stops the run with a banner that names which cap was hit. Every call, live or replayed, is logged in `model_calls`; only live calls count against caps.
Cost is shown only when `PRICE_INPUT_PER_MTOK` and `PRICE_OUTPUT_PER_MTOK` are set.

## Replay mode

With `REPLAY=1` nothing leaves the machine. `llm.py` answers from recorded responses in `backend/replay/`, keyed by a SHA-256 of model, prompt, schema and image;
a request with no recording raises "Replay mode is on and no recorded response exists". Player and war data are served from `demo_pack/players` and `demo_pack/wars`.
Every live call and live API read saves its result, so recording is just running once with keys. The UI labels replayed data as **Replay**.

## Storage

SQLite at `backend/war_council.db`: `scout_maps`, `scout_images`, `runs`, `plans`, `events`, `village_states`, `player_profiles`, `model_calls`, `outcomes`, `lessons`
(plus the LangGraph checkpoint tables). `docs/EVIDENCE.md` is generated from this database and `demo_pack/benchmark.json` by `scripts/make_evidence.py`.
