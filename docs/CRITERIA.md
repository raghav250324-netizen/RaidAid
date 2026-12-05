# Judging criteria checklist

The rows below are the four judging metrics and the sub-items given in the task brief. Extend the table if the brief's list changes.

**What "verified" means here.** There are no CoC API credentials, Gemini key, real screenshots or village exports on this machine
(`backend/.env` is blank), so **nothing has been run against real data**. Every row has two proofs, and the last column says which kind is missing:

1. **Tests:** `cd backend; uv run pytest -q` (315 passed, 12 skipped Postgres-only tests, 95% line coverage of `backend/app`; the model is stubbed, the validators, scheduler, budgets and rules are the real code).
   Prompt-injection text ("ignore previous instructions...") is fed through every path where player or screenshot text meets a model, and the validators, budgets and rules still hold (`tests/test_security_injection.py`).
2. **Fixture in a real browser:** `scripts/seed_qa.py` builds a synthetic base and a village (clearly named "QA fixture", never real data) through the real code,
   and `scripts/flows.ts` drives Chromium through each flow, `scripts/smoke.ts` checks every route with axe at 1366x768 and 390x844 (51 checks, all passing), `scripts/snap.ts` saves screenshots at 1366x768 and 1920x1080.

"Real data: not run" means the path was proven with the stub and the fixture, and still needs one run with a real key, a real screenshot or a real export.

Status: **done** / **partial** / **missing**.

## Battle & Scouting (30%)

| # | Requirement | Status | How verified | Real data | Where to see it |
|---|---|---|---|---|---|
| B1 | Reads real enemy layouts from a screenshot | partial | Scout pipeline, validators and side counts tested with a stubbed model; upload, paste, drop and the friendly "no model key" error checked in the browser. The review boxes sit on the image's own frame, so they stay on the buildings at any image shape (test, and a Chromium layout check) | not run (needs a Gemini key and a real screenshot) | Scout |
| B2 | Maps key threats: Scattershots, Infernos, Air Defenses, Clan Castle range | done | Key threats card lists them with box ids (test + browser). The Clan Castle is a scout label (building only). Its range ring says "range unknown" because the bundled game data has no Clan Castle range | not run | Scout sidebar, Blueprint |
| B3 | Viable plan: army, funnel entry, spell timings | done | Council tests (validate, Critic loop, human escalation); timed Attack Script with waves, spells, heroes, siege, Clan Castle | not run | War Room, Attack Blueprint |
| B4 | Critic checks trap zones and pathing before the plan is shown | done | Trap zones and per-route path findings are computed in code and given to the Critic (test asserts they are in its prompt). The script is stored only after the loop ends | not run | War Room feed, Blueprint "How the council decided" |
| B5 | Annotated blueprint | done | Browser: entry arrows, funnel zone, spell circles at true radius, hero paths, hatched trap zones, a legend for each layer's colour and line style, PNG export downloads. The script reads like a call ("Deploy 4 Giants on the bottom-left edge"); exact points are in the Judge view (test) | not run | Attack Blueprint; War Room Battle tab |
| B6 | Live raid callouts | done | Raid Call reads each step aloud and shows it large as the replay reaches it (browser check on the banner). Start it when you deploy; it is timed, not synced to the game | n/a | Blueprint: Play, Voice |
| B7 | Accepts a screenshot or a live stream | done | Screenshot upload, paste, drop; Live scout via screen share with "Scan this frame" and optional auto-scan that stops at the budget cap (browser check with a fake capture source) | not run (a real emulator window, a real scan) | Scout |

## Upgrade & Economy (25%)

| # | Requirement | Status | How verified | Real data | Where to see it |
|---|---|---|---|---|---|
| U1 | Pulls village state | done | Player-to-state mapping tested; raw API responses are saved and served in Replay (tested offline) | not run (needs CoC credentials) | Village |
| U2 | Spots an idle lab and builders finishing soon | done | Village export importer (tested) gives builders, lab and hero timers; callouts for "builder finishes within 3 h" and "laboratory is idle" (tests + browser). Without an export these say Unknown | not run (the importer has never seen a real export) | War Room Village tab, briefing |
| U3 | Reads the clan war / CWL schedule so heroes are not down on war day | done | The war or CWL window is read, its source and times are shown, the hero lock is applied and re-checked, a hero still upgrading at war start is called out. CWL round number is Unknown | not run | War Room Village tab |
| U4 | Optimises builders, lab, heroes and loot within real game constraints | partial | Scheduler uses game-data costs and times, tested. Loot: typed gold, elixir and dark elixir (export amounts win). Storage buildings are read from the export (kind, count, levels), and "storage near full" and "spend before overflow" run on them through one shared check (tests, with a test-only capacity table). **Gap:** coc.py's bundled game data has no storage capacities (its storage levels list only cost, time, hitpoints and dps), so every capacity is Unknown and near-full storage is not checked; the import says "storage capacity: Unknown" and the schedule explains why. Filling `STORAGE_CAPACITY` in `backend/app/game_data.py` from a trusted source switches it on | not run | Village |
| U5 | Verified before it is shown | done | The Village tab shows nothing but "the Critic is checking" until the run is approved or accepted with issues (browser check on a finished run; test on the states) | n/a | War Room Village tab |

## Agent Teamwork & Guardrails (25%)

| # | Requirement | Status | How verified | Real data | Where to see it |
|---|---|---|---|---|---|
| T1 | Agents verify and critique each other | done | Validator, Critic, revise loop (max two rounds), human escalation, conflict cards between battle and village plans (tests) | not run | War Room feed |
| T2 | Remember past runs | done | Lessons are used in prompts and the feed shows "Memory: lesson #id" (test + browser). Lessons exist only after you record an attack outcome | not run | War Room feed |
| T3 | Obey user rules (for example "prefer offense over defenses") | done | Rules editor saves `knowledge/rules.json`; code orders upgrades by offense / defense / balanced; a "Rules check" badge lists each rule as passed, blocked or Unknown (tests + browser) | n/a | Rules; War Room and Blueprint headers |
| T4 | Obey API and token budgets | done | One model gateway enforces per-run calls, per-run tokens and per-day calls and stops the run with a banner; cost only with a price table (tests with a stubbed Gemini client). Live scan stops when the cap is hit | not run (counts are from a stub) | Rules; War Room banner and budget meter |

## Dashboard & Polish (20%)

| # | Requirement | Status | How verified | Real data | Where to see it |
|---|---|---|---|---|---|
| D1 | Live view of each agent's reasoning and debate | done | Event feed over WebSocket; every model step shows a "Why:" rationale the agent fills in (tests + browser). If the model leaves it empty the feed says so | not run | War Room |
| D2 | Annotated map: entry arrows, funnel zones, spell drops | done | Browser: War Room Battle tab and Blueprint | not run | War Room Battle tab, Blueprint |
| D3 | Interactive upgrade timeline | done | Lanes on a time axis with war windows and idle gaps; pin and veto, then re-plan; the Optimizer re-plans and the Critic re-checks (test of the fork; browser check on the controls). The re-plan itself needs a model | not run (re-plan needs a model) | War Room Village tab |
| D4 | Pause and override | done | Visible on every run; Override pauses a running run first (tests for pause, resume, override; browser check they are visible) | n/a | War Room top bar |
| D5 | Plain-English battle and progression briefings | done | Battle: Critic's five lines. Progression: written by code from the schedule (tests + browser) | not run | War Room, Village tab |

## Known limits

- Defense and Clan Castle ranges are not in the bundled game data: rings say "range unknown" and the Roast vulnerability factor that needs them is Unknown. Fill `DEFENSE_RANGES` in `backend/app/game_data.py` from a source you trust.
- Storage capacities are not in the bundled game data: storages from the export are listed with their levels, but their capacity is Unknown and near-full storage is not checked. Fill `STORAGE_CAPACITY` in `backend/app/game_data.py` from a source you trust.
- `knowledge/strategies.md` has no `Spell priority:` line, so spell-spot ties are broken by position only.
- Trap zones are estimates ("Estimated - traps are invisible in scout view").
- The village export is read using coc.py's ids and a `timer` field. It has not been checked against a real export.
