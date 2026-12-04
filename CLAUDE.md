# Project
War Council: a team of AI agents that helps a Clash of Clans player plan war attacks (from a war-scout
screenshot) and upgrades (from the in-game village export), using real data from the official API.
This is a 24-hour hackathon build by one developer. Priority order: a working end-to-end demo, then clean UI, then extra features.

# How it works
- Agents: Base Scout, Battle Strategist, Village Optimizer, Critic / Verification, wired with LangGraph.
- Code decides what is possible, agents decide what is best: validators and the scheduler never call an LLM.
- Every model call goes through app/llm.py (budget caps, usage counts, record/replay). Nowhere else.
- Every agent step emits an event (run_id, agent, type, text, data) for the live War Room.
- The War Room dashboard is the core product, not an admin dashboard.

# Tech stack (do not change without asking)
- Frontend: React + Vite + TypeScript + Tailwind + shadcn/ui + lucide-react (frontend/, port 5173, /api and /ws proxied to 8000)
- Backend: Python 3.12 + FastAPI + uv; coc.py; google-genai (Gemini); LangGraph + SQLite checkpointer; Pillow (backend/, port 8000)
- Database: SQLite (backend/war_council.db)
- AI: Gemini, model IDs from .env (VISION_MODEL, TEXT_MODEL). Read current docs before using an SDK feature.
- Windows + PowerShell. Use pathlib. No Docker.
- Do not add new libraries or frameworks without asking first.

# How to run
- Install: cd backend; uv sync   |   cd frontend; npm install
- Start: ./start.ps1  (API docs http://localhost:8000/docs, UI http://localhost:5173; -Reset wipes the database)
- Replay mode (no network): set REPLAY=1 in backend/.env
- Test: cd backend; uv run pytest -q

# How to work
- Work in small steps: one task at a time, then stop and wait for my next instruction.
- If my message is already a numbered spec, treat it as the approved plan and build it. For vague or big tasks, give me a 3 to 5 line plan and wait.
- After each task, run the tests or the app and confirm it works. If it still fails after two fix attempts, stop and tell me.
- Only touch the files needed for the task. Do not refactor unrelated code.
- Keep code simple and readable. I must be able to explain every part to the judges.
- If something is unclear, ask one short question instead of guessing.
- Keep replies short: what you changed, which files, how to check it. Do not repeat whole files.
- Do not open node_modules, .venv, *.db or large images unless asked.

# Honesty rules
- Never fake a feature, hardcode fake results, or invent data and present it as real.
- Never invent game facts (troop names, levels, costs, times, limits). Use the API or game data; if unknown, show "Unknown".
- Agents must never claim to see traps, Clan Castle troops or defense levels in a scout screenshot.
- Accuracy, cost and timing numbers in the UI must be measured, never typed in.
- Label replayed data as "Replay" in the UI.

# Error handling
- Friendly error messages in the UI (no raw stack traces). Empty, loading and error states on every screen.
- Validate user input (tags, images, export JSON) before using it.

# Design
- Dark theme. Colors: background #0B0D12, surface #12151C, raised #1A1E28, border #262B38, text #E8EAF0, muted #8B93A7,
  accent #6C7BFF, success #3DD68C, warning #F5B544, danger #FF5C6C.
- Agent colors: Base Scout #3CC6C9, Battle Strategist #A99BFF, Village Optimizer #7BD88F, Critic #FF8A6B (always with name or icon).
- Fonts: Inter (UI), JetBrains Mono (numbers, timers), Oxanium (page titles only).
- 8px grid, 12px card radius, 8px button radius. Responsive, keyboard accessible, visible focus states.
- Match the screens in design/ when they exist. No Supercell art, logos or fonts. Footer shows the unofficial fan-content notice.

# Git
- After each working task, commit with a short, clear message and push to main.
- Never force-push, never use reset --hard, never delete branches. Ask before creating a branch.
- Never commit .env files, API keys, passwords or tokens.

# Security
- No secrets in source code or in this file. Do not run commands that delete files, install global packages,
  or send data outside this machine without asking (project dependencies with uv or npm are fine).

# Out of scope (do not build unless I ask)
- Any automation of game input (bots, auto-attacks), accounts and login, payments, Builder Base, Clan Capital.