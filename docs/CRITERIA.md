# Judging criteria checklist

`docs/problem_statement.md` does not exist in this repository, so the "your solution should include" list could not be read.
The rows below are the four judging metrics and the sub-items given in the task brief. If the file is added, extend the table.

**How "verified" is meant.** There are no CoC API credentials, Gemini key, real screenshots or village exports on this machine
(`backend/.env` is blank), so nothing here has been run against real data. "Verified" means: automated tests (`cd backend; uv run pytest -q`),
and the QA fixture (`scripts/seed_qa.py`: a drawn base, a stubbed model, the real validators, council, scheduler and UI) opened in a browser by `scripts/snap.ts`.
Anything that needs the real API, a real screenshot or a real model is marked **needs real data**.

Status: **done** / **partial** / **missing**.

## Battle & Scouting (30%)

| # | Requirement | Status | How verified | Where to see it |
|---|---|---|---|---|
| B1 | Reads real enemy layouts from a screenshot | partial | Scout pipeline tested with a stubbed model; **needs real data** | Scout: upload, then scan |
| B2 | Maps key threats: Scattershots, Infernos, Air Defenses, Clan Castle range | missing | Labels exist for three; no Clan Castle label, no threats card, no Clan Castle ring | |
| B3 | Viable plan: army, funnel entry, spell timings | done | Council tests; fixture run in the War Room | War Room, Attack Blueprint |
| B4 | Critic checks trap zones and pathing before the plan is shown | partial | Trap zones are computed in code; the Critic is not given them or the path findings | |
| B5 | Annotated blueprint | done | Fixture opened in a browser at 1366x768 and 1920x1080 | Blueprint |
| B6 | Live raid callouts | partial | Raid Call reads steps during replay; no live callout banner | Blueprint, Voice toggle |
| B7 | Accepts a screenshot or a live stream | partial | Screenshot upload, paste and drop work; no live stream | Scout |

## Upgrade & Economy (25%)

| # | Requirement | Status | How verified | Where to see it |
|---|---|---|---|---|
| U1 | Pulls village state | done | Unit tests on the player-to-state mapping; **needs real data** | Village |
| U2 | Spots an idle lab and builders finishing soon | missing | No village export import, no callouts | |
| U3 | Reads the clan war / CWL schedule so heroes are not down on war day | partial | Hero lock tested; the schedule source (war or CWL round) is not shown | War Room, Village tab |
| U4 | Optimises builders, lab, heroes and loot within real constraints | partial | Scheduler tested; no export import, no way to enter loot | Village |
| U5 | Verified before it is shown | partial | Critic loop tested; the UI shows the plan before the Critic finishes | War Room, Village tab |

## Agent Teamwork & Guardrails (25%)

| # | Requirement | Status | How verified | Where to see it |
|---|---|---|---|---|
| T1 | Agents verify and critique each other | done | Council tests: validator, Critic, revise loop, conflict notes | War Room feed |
| T2 | Remember past runs | partial | Lessons are stored and fed to the agents; the player cannot see when one is used | War Room feed |
| T3 | Obey user rules (for example "prefer offense over defenses") | partial | `knowledge/village_rules.json` is read; no editor, no check badge | |
| T4 | Obey API and token budgets | partial | A global live-call cap exists; no per-run, per-day or token caps | Budget meter |

## Dashboard & Polish (20%)

| # | Requirement | Status | How verified | Where to see it |
|---|---|---|---|---|
| D1 | Live view of each agent's reasoning and debate | partial | Event feed over WebSocket; no short rationale per step | War Room |
| D2 | Annotated map: entry arrows, funnel zones, spell drops | partial | On the Blueprint page only; not in the War Room Battle tab | Blueprint |
| D3 | Interactive upgrade timeline | missing | | |
| D4 | Pause and override | done | Pause, resume and override tested | War Room top bar |
| D5 | Plain-English battle and progression briefings | partial | Battle briefing only | War Room |
