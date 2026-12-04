# Submission check

Last run: 2026-12-05, on the developer's Windows machine. Only results that were actually observed are listed.
"Blocked" means the check could not run here (reason given), not that it passed.

## What CI runs

`.github/workflows/tests.yml` runs one job: `uv sync` and `uv run pytest -q` in `backend/` (Replay mode, no secrets).
It has no lint, format, typecheck, coverage, frontend build, smoke test or audit step. The checks below were run by hand.

## Results

| Check | Result | Notes |
|---|---|---|
| Backend tests (`uv run pytest -q`) | **pass** | 242 passed, 1 skipped. Re-run after the cleanup below: same result |
| Test coverage (`pytest-cov`, run with `uv run --with`, not added to the project) | **94%** of 3272 statements in `backend/app` | Lowest: `village.py` 71%, `main.py` 79%, `clan.py` 83%, `routes/benchmark.py` 86% |
| Backend smoke test (uvicorn, `REPLAY=1`, empty keys) | **pass** | `/docs`, `/openapi.json`, `/health`, `/rules` return 200. `/benchmark` returns 404 on purpose until `scripts/benchmark.py` has been run |
| Lint (ruff, default install) | **partly done** | 9 unused imports and 9 dead `noqa` markers removed (behaviour unchanged, tests green). 56 other findings left, see below |
| Format check (`ruff format --check`) | **not adopted** | 72 of 86 files would change. The project has no formatter configured, so this would be a repo-wide rewrite. Not done |
| Typecheck, Python (pyright) | **not adopted** | 147 errors, mostly Pydantic and coc.py attributes the checker cannot see. No project config for it. Not done |
| `pip-audit` | **blocked** | Read timeout reaching pypi.org from this machine. Last clean result is in commit 42ae82e (Security 8) |
| Frontend `npm ci` | **blocked** | EPERM: a running node process holds `lightningcss.win32-x64-msvc.node`. A second attempt in a clean copy failed because the npm registry here reports `@vitejs/plugin-react@6.3.1` as missing |
| Frontend lint (`oxlint`), typecheck + build (`tsc -b && vite build`) | **blocked** | Needs the install above. Not run, so no claim either way |
| `npm audit` | **blocked** | The audit endpoint returned an error from this machine. Last clean result is in commit 42ae82e |
| Browser flow checks (`scripts/flows.ts`) | **not run** | Needs the frontend install. CRITERIA.md records 31 passing checks from an earlier run |

**Side effect to fix:** my first `npm ci` removed part of `frontend/node_modules` before it hit the lock. That folder is gitignored, so no source changed,
but `npm run dev` will not work until you close all node processes (including the dev server and editor language servers), then run `cd frontend; npm ci`.

## The passes

Evidence is the git history on `main` plus the code. Nothing was marked done on the strength of a commit message alone.

| Pass | Status | Evidence |
|---|---|---|
| Security | **done** | Commits `618c7b0` to `0883ec6` (Security 1 to 10): secret scan, env-only secrets and log redaction, input validation, `safe_join` paths, strict model output, CORS, headers, rate limit, WebSocket checks, `SECURITY.md`, `backend/tests/test_security_*.py` (all pass) |
| Testing | **partly done** | Suite grew to 242 tests, 94% coverage (measured above). **Missing:** CI does not run coverage, and there is no frontend test job. Adding `pytest-cov` or a CI job means a new dev dependency or workflow, which CLAUDE.md says to ask about first |
| Code quality | **partly done** | Unused imports removed in this pass. **Not done:** formatter, linter and type checker are not configured; 56 ruff findings remain (import order, `datetime.UTC`, 8 blind `except` clauses, a few style items) |
| Efficiency | **no evidence** | No commit or code change mentions it, and no timing was measured. Nothing was changed. Any speed claim would need a measurement first |
| Accessibility | **partly done** | The UI already has ARIA labels, roles and focus styles in 43 files (found in the source). There is no commit for an accessibility pass, no automated check, and I could not run the app to test keyboard flow or contrast. Treat as unverified |
| Tagline / welcome card | **not done** | No tagline or welcome text exists anywhere in `frontend/src`. I did not invent wording, and could not build or view the frontend to check a new component, so I left it. Send the tagline text and I will add it |
| Alignment | **partly done** | Docs now agree with the measured test count (CRITERIA.md said 166, now 242). Visual alignment to `design/` was not re-checked, because the frontend could not be run |

## Remaining findings (not changed)

Ruff, from the inherited default rule set: import sorting (23), `timezone.utc` vs `datetime.UTC` (12), blind `except` (8), `zip` vs `pairwise` (3), nested `with` (3), and 7 single items.
None change behaviour. Pyright findings are Optional-member access and Pydantic `BaseModel` attribute access in `replan.py`, `routes/runs.py` and `war_targets.py`, and are untouched.

Known app limits are unchanged and listed in `docs/CRITERIA.md`. Every "Real data" cell there is still "not run": no Gemini key, CoC credentials, real screenshot or real export were available.

## To finish on a machine with network access

1. Close all node processes, then `cd frontend; npm ci; npm run lint; npm run build; npm audit`.
2. `cd backend; uv run pip-audit`.
3. `cd frontend; npx playwright ...` flow checks (`scripts/flows.ts`) with `scripts/seed_qa.py`.
4. Decide whether to adopt ruff, `ruff format` and `pytest-cov` (needs your approval; the format change touches 72 files).
5. Send the tagline text for the welcome card.
