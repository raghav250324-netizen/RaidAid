# Screenshots

Six screenshots are wanted. Use exactly these filenames (1366x768 PNG).

| File | Screen | Status |
|---|---|---|
| `war-room.png` | War Room with a finished run | QA fixture (synthetic, not real data) |
| `scout-review.png` | Scout Review after a scan, with the boxes visible | **not captured yet** |
| `attack-blueprint.png` | Attack Blueprint | QA fixture (synthetic, not real data) |
| `village-planner.png` | War Room, Village tab (upgrade timeline) | QA fixture (synthetic, not real data) |
| `rules-memory.png` | Rules page (rules, budgets, memory) | QA fixture (synthetic, not real data) |
| `judge-view.png` | Judge view (measured baseline comparison) | QA fixture (synthetic, not real data) |

The five existing files were produced by `scripts/snap.ts` from the QA fixture: a drawn base, a stubbed model and a player called "QA fixture".
They show the layout only. They are **not Replay data and not real results**. Replace them with captures from real data before submitting.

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
