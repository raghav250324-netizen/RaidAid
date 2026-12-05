# RaidAid

**Four AI agents argue. You decide.**

RaidAid checks your real Clash of Clans account, scouts the enemy base, and lets four agents argue until the war plan survives - while you watch and overrule them.

[![CI](https://github.com/raghav250324-netizen/RaidAid/actions/workflows/tests.yml/badge.svg)](https://github.com/raghav250324-netizen/RaidAid/actions/workflows/tests.yml) [![Lint](https://github.com/raghav250324-netizen/RaidAid/actions/workflows/lint.yml/badge.svg)](https://github.com/raghav250324-netizen/RaidAid/actions/workflows/lint.yml) [![Coverage gate](https://github.com/raghav250324-netizen/RaidAid/actions/workflows/coverage.yml/badge.svg)](https://github.com/raghav250324-netizen/RaidAid/actions/workflows/coverage.yml)

![Attack Blueprint](docs/screenshots/attack-blueprint.png)

*Attack Blueprint. This image is from the synthetic QA fixture (a drawn base, a stubbed model), not real data. See [docs/screenshots/README.md](docs/screenshots/README.md).*

## Judging criteria at a glance

Weights come from [docs/CRITERIA.md](docs/CRITERIA.md), which lists the four metrics and their sub-items as given in the task brief.
Nothing has been run against real data yet (no CoC credentials, Gemini key or real screenshots were available when this was written); "not measured yet" means exactly that.

| Metric (weight) | What we built | Where in the code | Evidence |
|---|---|---|---|
| **Battle & Scouting (30%)** | Base Scout reads a screenshot, paste, drop or shared window and finds key defenses with box ids. Battle Strategist plans; a timed Attack Script with spells, heroes and siege follows. Trap zones are estimated in code. The Critic reviews with trap and path findings before the plan is shown. | `backend/app/agents/scout.py`, `strategist.py`, `critic.py`, `backend/app/checks/scout_counts.py`, `army.py`, `script.py`, `traps.py`, `overlays.py` | Screenshot: `docs/screenshots/attack-blueprint.png` (fixture). Scout accuracy: **not measured yet**, run `cd backend; uv run python ../scripts/benchmark.py --village ../demo_pack/exports/village.json`, then see [docs/EVIDENCE.md](docs/EVIDENCE.md) |
| **Upgrade & Economy (25%)** | Player state from the official API plus the in-game village export (builders, lab, hero timers). War or CWL schedule with its source and times. Callouts, hero lock before war, pin or veto and re-plan. | `backend/app/village.py`, `village_export.py`, `agents/village_optimizer.py`, `checks/schedule.py`, `checks/callouts.py`, `council/village_graph.py` | Screenshot: `docs/screenshots/village-planner.png` (fixture). Real-data run: **not measured yet** (needs CoC credentials) |
| **Agent Teamwork & Guardrails (25%)** | Validator, Critic and Strategist or Optimizer revise each other (max two rounds, then a human decides). Lessons from past outcomes. Rules editor with a "Rules check". Per-run, per-token and per-day caps that stop a run. | `backend/app/council/graph.py`, `memory.py`, `rules.py`, `checks/rules_check.py`, `llm.py` | Screenshot: `docs/screenshots/rules-memory.png` (fixture). Tests: `cd backend; uv run pytest -q` (315 passed, 12 Postgres-only tests skipped on the last run, with the model stubbed). Objections that changed a plan, validator repairs, rule checks: [docs/EVIDENCE.md](docs/EVIDENCE.md), **not measured yet** until a run exists: `cd backend; uv run python ../scripts/make_evidence.py` |
| **Dashboard & Polish (20%)** | War Room live feed with a rationale on every model step, annotated Attack Blueprint, interactive upgrade timeline, Pause and Override on every run, plain-English briefings, Judge view. | `frontend/src/pages/`, `frontend/src/components/war-room/`, `backend/app/routes/ws.py`, `events.py` | Screenshots: `docs/screenshots/war-room.png`, `judge-view.png` (fixture). Browser checks: `scripts/flows.ts` (31 checks, see CRITERIA.md) |

## Why RaidAid

- **Grounded:** plans use only your real troops, levels and war dates.
- **Argued:** a Critic / Chief Reviewer must approve every plan, and you can see each objection change it.
- **Yours:** pause, override and set the rules and the budget.

## The problem

A general chatbot will happily plan your war attack with troops you do not own, at levels you have not reached, on a day your heroes are upgrading.
Planning a war attack and an upgrade schedule needs facts from your real account, a careful read of the enemy base, and someone to check the plan before you spend an attack on it.

## How it works

| Role (problem statement) | In the app | What it does |
|---|---|---|
| Scout Agent | Base Scout | Reads the war-scout screenshot: key defenses with boxes, weak points, entry zones |
| Battle Tactician | Battle Strategist | Drafts and revises the attack plan and the timed Attack Script |
| Chief Reviewer | Critic / Chief Reviewer | Objects to the plan, gives a verdict, writes the briefing |
| Upgrade & Economy Agent | Village Optimizer | Ranks upgrades; code schedules them around the war calendar |

Code decides what is possible (validators, scheduler, risk score, rules check, budget caps never call a model); agents decide what is best.
Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

```
 screenshot --> Base Scout --> code cleans + counts --> you confirm the map
                                                              |
 official API + village export --> your real army ------------+
                                                              v
        Battle Strategist --> code validator --> Critic / Chief Reviewer --+--> briefing
              ^                                                            |
              +------------------ revise (max 2 rounds) <------------------+--> you accept or reject
 Village Optimizer --> code scheduler + validator --> Critic (same loop)
 every step emits an event --> War Room feed;  every model call goes through app/llm.py (caps, usage, replay)
```

## Quick start (Windows)

Prerequisites: Windows with PowerShell, [uv](https://docs.astral.sh/uv/) (Python 3.12 is installed by uv), Node.js and npm.

```powershell
cd backend; uv sync            # install the backend
cd ../frontend; npm install    # install the UI
```

Copy `backend/.env.example` to `backend/.env` and fill in:

| Field | Meaning |
|---|---|
| `COC_EMAIL`, `COC_PASSWORD` | Login for the official Clash of Clans developer API (coc.py) |
| `GEMINI_API_KEY` | Google Gemini key |
| `VISION_MODEL`, `TEXT_MODEL` | Gemini model ids for screenshots and for text |
| `REPLAY` | `1` serves saved data and recordings and makes no network calls |
| `PRICE_INPUT_PER_MTOK`, `PRICE_OUTPUT_PER_MTOK`, `PRICE_CURRENCY` | Optional. Without both prices the app shows calls and tokens, never a cost |

Start both servers from the repo root:

```powershell
./start.ps1          # add -Reset to wipe backend/war_council.db
```

API docs: http://localhost:8000/docs. UI: http://localhost:5173.

## Run without keys (Replay)

```powershell
$env:REPLAY = "1"; ./start.ps1
```

Replay serves player and war data from `demo_pack/players` and `demo_pack/wars` and model answers from `backend/replay/`. All of it is labelled **Replay** in the UI.
**Status: those folders hold no recordings yet** (`demo_pack/` has only empty `.gitkeep` files). A recording is made by running once with keys and `REPLAY=0`;
every live call and live read saves itself. Until then Replay mode shows friendly "no recorded response" messages instead of results.
The tests need neither keys nor network: `cd backend; uv run pytest -q`.

## Measured results

Headline numbers come from [docs/EVIDENCE.md](docs/EVIDENCE.md), which `scripts/make_evidence.py` writes from `demo_pack/benchmark.json` and the SQLite database.

**Not measured yet.** No benchmark has been run and the database holds no runs, so EVIDENCE.md says "not measured yet" for every table. To measure:

```powershell
cd backend
uv run python ../scripts/benchmark.py --village ../demo_pack/exports/village.json   # needs demo_pack/screenshots + ground_truth
uv run python ../scripts/make_evidence.py
```

## Screenshots

Six screenshots, all in `docs/screenshots/`. All come from the synthetic QA fixture (a drawn base, a stubbed model), so they show layout only, not real results.

| File | Screen |
|---|---|
| `docs/screenshots/war-room.png` | War Room |
| `docs/screenshots/scout-review.png` | Scout Review after a scan, boxes visible. **Replay data**: the fixture's stored scan, replayed through the page |
| `docs/screenshots/attack-blueprint.png` | Attack Blueprint |
| `docs/screenshots/village-planner.png` | Village Planner |
| `docs/screenshots/rules-memory.png` | Rules & Memory |
| `docs/screenshots/judge-view.png` | Judge view |

## Accessibility

What the interface does, and how each point is checked. The checks run in CI (`npm run smoke` and `npm test` in `frontend/`).

- **Structure.** Every page has header, navigation, main and footer landmarks and exactly one `h1`, including its empty, loading and error states.
- **Skip link.** "Skip to content" is the first Tab stop and moves focus to the main content.
- **Keyboard.** Every control works from the keyboard: map layer toggles, replay controls, pin and veto buttons, dialogs. The attack map takes the arrow keys to pan and `+` and `-` to zoom. Each bar on the upgrade timeline is focusable and read out in full.
- **Focus.** A visible focus ring is always drawn.
- **Live updates.** The debate feed is an `aria-live` list, so new agent messages are announced. Auto-scroll is instant when the system asks for reduced motion.
- **Text alternatives.** The attack map has a hidden text version listing every defense (with "Unknown" where no level was typed) and, on the War Room map, every plan step. The Attack script list sits next to the blueprint.
- **Raid Call captions.** Each step is shown as large text as the replay reaches it, with or without the voice on.
- **Forms.** Every input and select has a label.
- **Motion.** Animation and transitions are switched off under `prefers-reduced-motion`.
- **Text size and contrast.** Nothing is smaller than 12px (map labels included) and every text colour has at least 4.5:1 contrast on every surface; a unit test checks both.
- **Map legends.** Each map layer toggle reports whether it is on, and a legend shows each layer's colour and line style.
- **Automated check.** axe-core runs in a real browser on all 11 routes at 1366x768 and at 390x844, and CI fails on any violation of any impact. The result is in [docs/SUBMISSION_CHECK.md](docs/SUBMISSION_CHECK.md).

Not checked: a real screen reader (NVDA, VoiceOver) has not been used, and axe cannot judge reading order or the quality of the labels. Colour contrast was checked by axe on those routes and by the token test, not on states axe does not see (for example a hovered step dimming the map).

## Limitations

- **Traps, Clan Castle troops and defense levels are invisible in a scout view.** The Base Scout never claims to see them.
- **Trap zones are estimates**, labelled "Estimated - traps are invisible in scout view". They are not measured against real attacks.
- **The risk score is a heuristic, not a win probability.**
- **Advice only.** RaidAid never touches the game: no bots, no auto-attacks.
- Defense and Clan Castle ranges are not in the bundled game data, so range rings say "range unknown".
- The village export importer has not been checked against a real export, and nothing has been run with a real Gemini key, real screenshots or CoC credentials. See [docs/CRITERIA.md](docs/CRITERIA.md) for each row.
- Storage capacity is not read from the export, so "storage near full" callouts fire only when storages are supplied.

## Tech stack and credits

Frontend: React, Vite, TypeScript, Tailwind, shadcn/ui, lucide-react. Backend: Python 3.12, FastAPI, uv, coc.py, google-genai (Gemini), LangGraph with a SQLite checkpointer, Pillow. Database: SQLite.
Fonts: Inter, JetBrains Mono, Oxanium. Player and war data come from the official Clash of Clans API via coc.py; unit and building facts come from coc.py's static data in `backend/app/game_data.py`, and anything it does not know stays "Unknown".

This material is unofficial and is not endorsed by Supercell. For more information see Supercell's Fan Content Policy: www.supercell.com/fan-content-policy
