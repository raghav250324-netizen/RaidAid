# Performance

Every number below was measured on one Windows laptop with `scripts/profile_run.py` (backend) and `vite build` (frontend). Nothing is estimated.
Re-run it to get your own: `cd backend; uv run python ../scripts/profile_run.py --repeats 7`.

## What is and is not measured

`profile_run.py` runs the QA fixture end to end: the Base Scout pipeline, one battle run (Strategist, validators, Critic loop), the attack script, and one
village run (importer, scheduler, Optimizer, Critic), each repeat in a fresh process with a fresh database.

- **Real code:** validators, scheduler, geometry, the LangGraph councils with their SQLite checkpointer, events, database writes.
- **Not real:** the model. There is no Gemini key on this machine and no recorded Gemini responses in the repository, so the model is replaced by the
  instant deterministic stub the tests use (`REPLAY=1` is set). **These numbers say nothing about Gemini's latency, which will dominate a live run.**
  They measure our own code, which is what the changes below could affect.

## Before and after (backend)

| Stage (median of repeats) | Before (5 repeats) | After (7 repeats) |
|---|---|---|
| Battle run | 0.090 s | 0.088 s |
| Attack script | 0.030 s | 0.029 s |
| Village run | 0.065 s | 0.065 s |
| Whole QA session | 0.356 s (0.353 to 0.407) | 0.355 s (0.338 to 0.368) |
| Time spent opening database connections (63 per session) | 0.119 s | 0.077 s |

| Measurement | Before | After |
|---|---|---|
| `db.connect()` | 1.314 ms | 0.258 ms |
| `list_events()` with 2,000 events in the table | 2.151 ms | 1.458 ms |
| `run_usage()` | 1.405 ms | 0.916 ms |
| Building the model client, per live call | 60.7 ms (rebuilt every call) | built once, then 0.000 ms (`llm._client`) |

**Reading these honestly.** The small, per-call costs got clearly smaller. The whole QA session did not get measurably faster: the connection savings
(about 40 ms) are the same size as the run-to-run spread (the "before" repeats ranged 0.353 to 0.407 s). The model-client saving only applies to live calls,
which cannot be run here, so its 60 ms is measured as the cost of building a client, not as a live run getting faster.
(The two fresh-client numbers differ between runs, 60.7 ms vs 43.1 ms, because that benchmark is noisy.)

## Before and after (frontend bundle)

| | Before | After |
|---|---|---|
| Main JavaScript chunk | 671.9 kB, one chunk (vite warned it was over 500 kB) | 482.7 kB (157.1 kB gzip) |
| Pages | all inside the main chunk | separate chunks, loaded when first opened: War Room 63.7 kB, Scout 25.0 kB, Attack Blueprint 18.9 kB, Village 4.4 kB, War targets 5.0 kB, Rules 4.2 kB |

The "before" gzip size was not recorded.

## What was changed

1. **Database schema and indexes run once per database file**, not on every connection (`db.connect`, `memory._conn`). The tables are checked again if the file was
   deleted. Five indexes were added for the lookups the app repeats: events and plans by run, the latest village state by player, and the call counts behind the
   budget caps. Existing databases get them on first use.
2. **One shared model client** per key and timeout (`llm._client`) instead of building a new one for every live call.
3. **Pages load on demand** (`React.lazy`), with a loading state and a friendly error if a page cannot load.
4. **`Server-Timing` header** on every API response: how long the app took to start answering. Visible in the browser's network panel.

## Already in place, so not changed

- Game data is loaded once (`game_data._static` is cached).
- Player profiles from the Clash of Clans API are cached with a maximum age (`db.get_profile`).
- A screenshot that was already scouted is answered from the saved result (the scout `cache_key`), so a repeated upload makes no model call.
- The scout page already waits 400 ms after an edit before saving the draft.

## Looked at and left alone

- **Running model calls at the same time (`asyncio.gather`).** The calls in one run depend on each other (detect, then weak points, then plan, then Critic, then
  briefing), so there is nothing independent to run together. Forcing it would change the results.
- **Caching the live Clash of Clans village fetch.** A short cache could show stale timers, which the project's honesty rules forbid for real player data.
- **Extra React memoisation.** No slow render was found, so there is nothing measured to improve.
