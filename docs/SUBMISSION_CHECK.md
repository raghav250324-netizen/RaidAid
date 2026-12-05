# Submission check

Last run: 2026-12-05, on the developer's Windows machine, in Replay mode (no Gemini key, no CoC credentials, no network for the app).
Every number below was read from the command's own output in that run. "Blocked" or "not run" means exactly that, not a pass.

## Results

| Area | Check (command) | Result |
|---|---|---|
| Code quality | `ruff check app tests` (includes flake8-bandit `S`, complexity `C901` max 10, `PLR0912/0913/0915/2004`) | **pass**, all checks passed |
| Code quality | `ruff format --check app tests` | **pass**, 93 files already formatted |
| Code quality | `mypy --strict app` | **pass**, no issues in 49 source files |
| Code quality | `eslint .` (`npm run lint`, typescript-eslint `recommendedTypeChecked`, jsx-a11y, react-hooks) | **pass**, no findings, no `eslint-disable` comments in `src` |
| Code quality | `tsc --noEmit` (`npm run typecheck`, app and node configs) | **pass**, no errors |
| Code quality | `prettier --check src` (`npm run format:check`) | **pass** |
| Code quality | `npm run build` (`tsc -b && vite build`) | **pass**, built in 2.2 s, main bundle 487.21 kB (158.56 kB gzip) |
| Security | `pip-audit` (backend) | **pass**, no known vulnerabilities |
| Security | `npm audit --omit=dev` (frontend) | **pass**, 0 vulnerabilities |
| Security | Secrets | **pass**, only `backend/.env.example` is tracked. CI adds a gitleaks scan of the whole history, CodeQL and Dependabot (not run locally: they run on GitHub). Controls and tests: [SECURITY.md](../SECURITY.md), `backend/tests/test_security_*.py` |
| Security | Frontend headers (`npm run smoke` against `vite preview`, which sends `public/_headers`) | **pass**: the UI is served with its Content-Security-Policy and the browser reports no CSP violation on any page |
| Testing | `pytest -q --cov=app` | **pass**, 315 passed, 12 skipped (Postgres-only, need `TEST_DATABASE_URL`), 95% of 3951 statements |
| Testing | `scripts/check_coverage.py` | **pass**: checks 95%, game data 97%, memory 100%, model gateway 98%, council routing 99%, overall 95% (targets 85% / 75%) |
| Testing | `vitest run` (`npm test`) | **pass**, 16 files, 76 tests |
| Testing | Browser smoke test (`npm run smoke`, Playwright, Replay mode, QA fixture) | **pass**, 51 checks: WebSocket delivered 11 messages, the debate feed shows 11 events, no uncaught page errors or console errors |
| Efficiency | Measured, not estimated | **done**: [PERFORMANCE.md](PERFORMANCE.md) has before and after numbers from `scripts/profile_run.py` and `vite build`. They measure our code with a stubbed model, not Gemini latency, and the doc says so |
| Accessibility | axe-core (WCAG 2 A and AA, 2.1 A and AA, 2.2 AA) in a real browser on all 11 routes (`/`, `/scout`, `/roast`, `/war-room` with and without a run, the village run's War Room, `/blueprint` with and without a run, `/village`, `/targets`, `/rules`) at 1366x768 and at 390x844 | **pass**: 0 violations of any impact on all 22 page loads, one `h1` per page |
| Accessibility | Text size and contrast | **pass**: no text under 12px in the components (test reads every `.tsx`), map labels are kept at 12 screen pixels or more; every text colour token has at least 4.5:1 contrast on every surface (test reads `tokens.css`) |
| Accessibility | Landmarks, skip link, keyboard | **pass**: header, nav, main, footer present; "Skip to content" is the first Tab stop and moves focus to main; map layer toggles report `aria-pressed` and work with Space; the map zooms with `+`; the map has a text version and a legend |
| Accessibility | Not checked | A real screen reader (NVDA, VoiceOver) has not been used. axe cannot judge reading order or label quality |
| Problem statement alignment | [CRITERIA.md](CRITERIA.md) | **partial, stated honestly**: the rows come from the task brief. Every "Real data" cell is still "not run" |

## What CI runs

`.github/workflows/tests.yml` (backend, frontend, smoke with axe, audit jobs), `lint.yml`, `coverage.yml`, `codeql.yml`, `secret-scan.yml`
(gitleaks), and Dependabot (`.github/dependabot.yml`). The test, lint and coverage jobs use Replay mode with empty keys.
Every workflow runs with `contents: read`; only CodeQL also has `security-events: write` to upload its results.

## Known limits (unchanged, not hidden)

- **No benchmark has been run.** `demo_pack/` holds only `.gitkeep` files (no screenshots, ground truth, village export or recordings), so `demo_pack/benchmark.json` does not exist.
  `GET /benchmark` answers 200 `{"status": "not_measured", "command": ...}`, and the Welcome page and Judge view show "Not measured yet" with that command and hide the proof chips. No console errors on any page (checked by `npm run smoke`). No numbers are invented to fill it.
- Nothing has run against a real Gemini key, real screenshots, a real village export or CoC credentials.
- Storage capacities and defense ranges are not in the bundled game data, so near-full storage is not checked and range rings say "range unknown".
- All six `docs/screenshots/` images are synthetic QA-fixture captures (layout only). `scout-review.png` is labelled Replay data: the fixture's stored scan, replayed through the page.
- Replay mode with no recordings shows "no recorded response" messages instead of results.
