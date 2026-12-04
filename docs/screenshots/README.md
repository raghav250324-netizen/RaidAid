# Screenshots

Six screenshots are wanted. Use exactly these filenames (1366x768 PNG).

| File | Screen | Status |
|---|---|---|
| `war-room.png` | War Room with a finished run | QA fixture (synthetic, not real data) |
| `scout-review.png` | Scout Review after a scan, with the boxes visible | **Replay data**: the QA fixture's stored scan, replayed through the page (see below) |
| `attack-blueprint.png` | Attack Blueprint | QA fixture (synthetic, not real data) |
| `village-planner.png` | War Room, Village tab (upgrade timeline) | QA fixture (synthetic, not real data) |
| `rules-memory.png` | Rules page (rules, budgets, memory) | QA fixture (synthetic, not real data) |
| `judge-view.png` | Judge view (measured baseline comparison) | QA fixture (synthetic, not real data) |

Five files were produced by `scripts/snap.ts` from the QA fixture: a drawn base, a stubbed model and a player called "QA fixture".
They show the layout only and are **not real results**.

`scout-review.png` was captured with Playwright in Replay mode (`REPLAY=1`, no model key). Scout Review shows boxes only after a scan, and a scan needs a model, so the capture
uploaded the fixture's own image through the real page and answered that one request with the fixture's stored scan (`GET /scout/<id>`). Nothing was edited. It is **Replay data**, still synthetic, not a real scan.
Replace all six with captures from real data when you have a key and a real screenshot.

## How to capture

Real data (preferred): run the app with your keys (`./start.ps1`), scan a real screenshot, make a plan, then save each screen at 1366x768
(browser dev tools device toolbar, or any screenshot tool).

Fixture (layout check only):

```powershell
cd backend; uv run python ../scripts/seed_qa.py
$env:WAR_COUNCIL_DB="..\qa\qa.db"; uv run uvicorn app.main:app --port 8000     # in backend/
npm run dev                                                                     # in frontend/
cd frontend; npm run snap                                                       # writes qa/*.png
```

`snap.ts` writes to `qa/` with its own names (for example `blueprint-1366x768.png`); copy and rename them to the filenames above.
