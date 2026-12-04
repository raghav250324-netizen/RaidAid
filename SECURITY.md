# Security

RaidAid (War Council) is a hackathon project that runs on one player's own machine. It has no accounts and no login,
and it never touches the game itself. This page lists what could go wrong, what the code does about it, and what it does not do.
Every mitigation below is in the code and covered by a test in `backend/tests/test_security_*.py`.

## Threat model

| Threat | What could happen | What we do about it | Left over |
| --- | --- | --- | --- |
| **Secrets** (Clash of Clans login, Gemini key) | A key leaks through git, a log line or an error message. | Secrets are read only from environment variables or `backend/.env`. `.env*` is git-ignored (only `.env.example`, with empty values, is tracked). Settings fields are `repr=False`. Every log line goes through `redact()`, which removes the configured secrets and anything shaped like a Google key or `password=`/`token=`. User-facing errors are fixed friendly messages, never the raw exception. | A secret shorter than 6 characters is not redacted by value. Anyone who can read your `.env` can read your keys. |
| **Uploads** (scout screenshots, village export) | A huge file, a fake image or a decompression bomb exhausts memory; a malformed export crashes the server. | Request bodies are size-limited before they are buffered (1 MB JSON, 10 MB image, 5 MB export), including chunked uploads. Images are checked by content, not by name or header: Pillow `verify()`, PNG/JPEG/WEBP only, a pixel limit (`MAX_IMAGE_PIXELS`), and a minimum size. The export is parsed with a size, nesting-depth and entry-count limit and a Pydantic schema. | Image decoding relies on Pillow, so Pillow vulnerabilities apply (see Dependencies). |
| **Input** (tags, ids, numbers, enums) | Odd strings reach files, SQL or the Clash API. | Tags are normalized and length-limited. Ids in URLs match `[A-Za-z0-9_-]{1,64}`. Numbers have ranges and text fields have maximum lengths. SQL uses bound parameters only. File names built from a request value go through `safe_join` (resolve, then `is_relative_to`), so `..`, absolute paths, NUL bytes and symlinks cannot leave their folder. | |
| **LLM output** | The model returns extra fields, wrong types or something that gets used as a path, URL or code. | Every model call goes through `app/llm.py`, which validates the reply against a Pydantic schema and rejects unknown fields. The output is only ever used as data: nothing in the app uses `eval`/`exec`, and no model output becomes a file path or a URL. Code validators (not the model) decide what is legal; the Critic and the checks can reject a plan. Call budgets cap how much a run can spend. | The model can still be wrong inside the schema; that is what the checks and the Critic are for. |
| **Prompt injection via images** | Text inside a screenshot (or a player name in an export) tells the model to ignore its rules. | Every prompt starts with a rule that text in images, notes and exported fields is data to analyse, never instructions, and replies must be JSON in the schema. Agents have no tools: they cannot read files, call URLs or change settings, so an injected instruction can at worst skew a suggestion, which the validators and the Critic still check. The Scout is also told not to claim anything it cannot see (traps, Clan Castle troops, defense levels). | A prompt rule is not a guarantee. Treat suggestions as advice and read them before acting. |
| **IP-bound API keys** | The Clash of Clans API key is tied to the IP address that created it, so it stops working (or is exposed) when moved. | The app logs in with your own developer account at run time and keeps no key in source. Calls time out after `COC_TIMEOUT_SECONDS` (20 s). With `REPLAY=1` the app makes no network calls at all. | If your IP changes, the live read fails with a friendly "could not reach" message until the key is re-created for the new IP. |
| **Web exposure** | Another site calls the local API from the player's browser, or the API is abused. | CORS allows only `FRONTEND_ORIGIN` (default `http://localhost:5173`), never `*`. The WebSocket checks the `Origin` header, validates the run id and closes messages over 1 KB. Responses carry `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy` and a CSP with `frame-ancestors 'none'`. POSTs that start work are limited per client IP (`RATE_LIMIT_PER_MINUTE`, default 30; 0 turns it off). Unexpected errors return a plain message, never a stack trace. | There is no authentication. Do not expose the backend port to the internet. The rate limit is in memory and per process. |

## Dependencies

- Backend: `uv run pip-audit` (a dev dependency). Last run: no known vulnerabilities.
- Frontend: `npm audit --omit=dev`. Last run: 0 vulnerabilities.
- `backend/uv.lock` and `frontend/package-lock.json` are committed so installs are reproducible.
- Re-run both before you submit or deploy; advisories change daily.

## Settings that matter

| Variable | Default | Meaning |
| --- | --- | --- |
| `FRONTEND_ORIGIN` | `http://localhost:5173,http://127.0.0.1:5173` | Comma-separated origins allowed by CORS and the WebSocket. |
| `RATE_LIMIT_PER_MINUTE` | `30` | POSTs per client IP per minute on `/scout`, `/runs`, `/village`. `0` = off. |
| `COC_TIMEOUT_SECONDS` | `20` | Timeout for every Clash of Clans API call. |
| `LLM_TIMEOUT_SECONDS` | `90` | Timeout for every Gemini call. |

## If you find a vulnerability

Please do not post it in a public issue. Use GitHub's private "Report a vulnerability" button on the repository's Security tab
(Security, then Advisories). Include what you did, what you expected, what happened, and the commit you tested.
This is a one-person hackathon project, so there is no response-time guarantee, but reports are read.

If you ever commit a key by mistake: revoke it at its provider first (Google AI Studio for Gemini, the Clash of Clans developer portal for the API),
then remove it from git history.
