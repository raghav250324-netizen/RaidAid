# Submission check

Last run: 2026-12-05, on the developer's Windows machine, in Replay mode (no Gemini key, no CoC credentials, no network for the app).
Every number below was read from the command's own output in that run. "Blocked" or "not run" means exactly that, not a pass.

## Results

| Area | Check (command) | Result |
|---|---|---|
| Code quality | `ruff check app tests` | **pass**, all checks passed |
| Code quality | `ruff format --check app tests` | **pass**, 86 files already formatted |
| Code quality | `mypy app` | **pass**, no issues in 48 source files |
| Code quality | `eslint .` (`npm run lint`) | **pass**, no findings |
| Code quality | `tsc --noEmit` (`npm run typecheck`, app and node configs) | **pass**, no errors |
| Code quality | `prettier --check src` (`npm run format:check`) | **pass** |
| Code quality | `npm run build` (`tsc -b && vite build`) | **pass**, built in 2.7 s, main bundle 482.76 kB (157.20 kB gzip) |
| Security | `pip-audit` (backend) | **pass**, no known vulnerabilities |
| Security | `npm audit --omit=dev` (frontend) | **pass**, 0 vulnerabilities |
| Security | Secrets | **pass**, only `backend/.env.example` is tracked; `git log --all -- backend/.env` is empty. Controls and tests: [SECURITY.md](../SECURITY.md), `backend/tests/test_security_*.py` |
| Testing | `pytest -q --cov=app` | **pass**, 244 passed, 1 skipped, 94% of 3340 statements |
| Testing | `scripts/check_coverage.py` | **pass**: checks 94%, game data 96%, memory 93%, model gateway 98%, council routing 99%, overall 94% (targets 85% / 75%) |
| Testing | `vitest run` (`npm test`) | **pass**, 9 files, 46 tests |
| Testing | Browser smoke test (`npm run smoke`, Playwright, Replay mode, QA fixture) | **pass**: WebSocket delivered 11 messages, the debate feed shows 11 events, no uncaught page errors |
| Efficiency | Measured, not estimated | **done**: [PERFORMANCE.md](PERFORMANCE.md) has before and after numbers from `scripts/profile_run.py` and `vite build`. They measure our code with a stubbed model, not Gemini latency, and the doc says so |
| Accessibility | axe-core (WCAG 2 A, AA, 2.1 AA) in a real browser on 7 pages (`/`, `/scout`, War Room, Blueprint, `/village`, `/targets`, `/rules`) | **pass**: 0 serious or critical findings, 0 minor, one `h1` per page |
| Accessibility | Landmarks, skip link, keyboard | **pass**: header, nav, main, footer present; "Skip to content" is the first Tab stop and moves focus to main; map layer toggle works with Space; map zooms with `+`; the map has a text version |
| Accessibility | Not checked | A real screen reader (NVDA, VoiceOver) has not been used. axe cannot judge reading order or label quality |
| Problem statement alignment | [CRITERIA.md](CRITERIA.md) | **partial, stated honestly**: `docs/problem_statement.md` does not exist in the repository, so the rows come from the task brief. Every "Real data" cell is still "not run" |

## What CI runs

`.github/workflows/tests.yml` (backend, frontend, smoke, audit jobs), `lint.yml` and `coverage.yml`. All use Replay mode with empty keys.

## Known limits (unchanged, not hidden)

- **No benchmark has been run.** `demo_pack/` holds only `.gitkeep` files (no screenshots, ground truth, village export or recordings), so `demo_pack/benchmark.json` does not exist.
  `GET /benchmark` answers 200 `{"status": "not_measured", "command": ...}`, and the Welcome page and Judge view show "Not measured yet" with that command and hide the proof chips. No console errors on any page (checked by `npm run smoke`). No numbers are invented to fill it.
- Nothing has run against a real Gemini key, real screenshots, a real village export or CoC credentials.
- All six `docs/screenshots/` images are synthetic QA-fixture captures (layout only). `scout-review.png` is labelled Replay data: the fixture's stored scan, replayed through the page.
- Replay mode with no recordings shows "no recorded response" messages instead of results.
