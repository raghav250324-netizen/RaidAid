# RaidAid

War Council: a team of AI agents that plans Clash of Clans war attacks and upgrades using real API data.
Code decides what is possible (validators, scheduler, budgets, rules); the agents decide what is best and check each other.

```powershell
cd backend; uv sync            # install
./start.ps1                    # run (from repo root; -Reset wipes the database)
cd backend; uv run pytest -q   # test
cd frontend; npm run build     # type-check and build the UI (dev server: http://localhost:5173)
```

Fill `backend/.env` first (see `backend/.env.example`): CoC API login, `GEMINI_API_KEY`, `VISION_MODEL`, `TEXT_MODEL`.
With `REPLAY=1` the app serves saved player and war data and recorded model responses, and labels them **Replay**.

## How we meet each criterion

The full table, with how each row was verified, is in [docs/CRITERIA.md](docs/CRITERIA.md). Summary:

| Criterion | What we built | Where to see it |
|---|---|---|
| **Battle & Scouting (30%)** | Base Scout reads a screenshot, paste, drop or a shared emulator window (Live scout). Key threats (Scattershots, Infernos, Air Defenses, Clan Castle) with box ids. Battle Strategist plan, then a timed Attack Script with deploy points, spells, heroes and equipment. Estimated trap zones are computed in code. The Critic reviews the script with the trap zones and path findings before it is shown. Raid Call reads the steps aloud. | Scout, Attack Blueprint, War Room Battle tab |
| **Upgrade & Economy (25%)** | Player state from the API plus the in-game village export (builders, lab, hero timers). War or CWL schedule with its source and times. Callouts for builders finishing within 3 hours, an idle lab, heroes upgrading at war start and storages near full. Typed loot when the export has none. Interactive timeline: pin or veto, the Optimizer re-plans, the Critic re-checks. Nothing is shown before the Critic verifies it. | Village, War Room Village tab |
| **Agent Teamwork & Guardrails (25%)** | Validator, Critic and Strategist or Optimizer revise each other (max two rounds, then a human decides). Lessons from past runs are used and shown as "Memory: lesson #id". Rules editor (offense / defense / balanced, hero-ready hours, call and token caps) saved to `knowledge/rules.json`, checked by code on every plan ("Rules check"), with per-run and per-day caps that stop a run with a banner. Cost is shown only if a price table is set in `.env`. | Rules, War Room feed and header |
| **Dashboard & Polish (20%)** | Live feed of every agent step with a one-line rationale. Annotated map (entry arrows, funnel, spell drops, trap zones). Interactive upgrade timeline. Pause and Override on every run. Plain-English battle and progression briefings. Judge view with the measured baseline comparison. | War Room, Attack Blueprint, Judge view |

Inputs are validated (tags, images, village export, rules) with messages that say what to do next. Honest limits: ranges for defenses and the Clan Castle are not in the bundled game data, so those rings say "range unknown"; trap zones are labelled "Estimated - traps are invisible in scout view".
