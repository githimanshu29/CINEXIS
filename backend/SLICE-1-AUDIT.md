# Slice 1 backend review

**Status at API 0.10.0 and migration 0008.** The backend loop runs under test with a temporary PostgreSQL instance, actual LangGraph persistence, synthetic films and intercepted catalogue calls. The [manual and scheduled journey](tests/test_diary_postgres.py) starts without preferences, publishes a shortlist, records display separately from generation, links an explicit viewing, updates its rating, saves a pacing answer and checks the next shortlist. The profile learns from the structured answer. The free-text reaction stays in the diary.

The complete local suite passed 260 tests with warnings treated as errors. Alembic upgraded an empty database, found no pending mapped schema changes, downgraded to 0007 and upgraded again. See [setup and verification](README.md). This is a backend checkpoint. No frontend, hosted job, laptop-off execution or live model-driven film selection was demonstrated. The API is for a trusted local owner and lacks authentication.

## Evidence

- [Rating and development results](app/evaluation/DEVELOPMENT.md) cover eight constructed rating pairs and ten development requests. The zero-shot rating comparison lacks frozen estimates. A saved prediction can have a null fit or missing audience. A saved mission without suitable observations may produce no prediction at all.
- [Reserved results](app/evaluation/FINAL.md) cover ten additional requests. Both paths found 12 of 13 relevant matches. One additional routed ID was irrelevant. Preserve this result and replace the cases before a new held-out comparison.
- [Provider contracts](tests/test_gateway.py) and [quota tests](tests/test_gateway_postgres.py) use fixtures. One earlier opt-in Gemini classification used a fixed synthetic brief. Groq remains fixture-only and live DeepSeek calls remain disabled. No live calls were used in this review. Specialist nominations and scoring run locally.
- A diary receipt is a client report. It cannot establish why a film was watched. No personal viewing data or real-world prediction accuracy was assessed.

## Adversarial cases

The rows below distinguish observed tests, supported subsets and outstanding work. A partial case has no blanket pass.

| Case | Evidence and boundary |
|---|---|
| T01 | Partial. [Preferences](tests/test_profile_postgres.py) retain conflicting evidence. Genre-specific exception prompts are absent. |
| T02 | Partial. [Questions](app/services/check_in.py) distinguish liked characters and disliked overall reaction. No villain-level text parser. |
| T03 | Partial. Rating, reaction and rewatch are distinct. Admiration has no dedicated field. |
| T04 | [Stage reactions](tests/test_postgres.py) can have opposite impacts. Midpoint and ending have independent keys. |
| T05 | [Interruption](tests/test_postgres.py) implies no dislike. [Resuming](tests/test_diary_postgres.py) requires review before discarding an invalid stop reason. Exact minute is unavailable. |
| T06 | [Stage reactions](tests/test_postgres.py) preserve predictable and satisfying together with a separate impact. |
| T07 | [Diary tests](tests/test_diary_postgres.py) hide and reopen questions. Accepted answers persist. Unsaved client drafts have no storage. |
| T08 | [Rewatches](tests/test_postgres.py) use separate UUIDs. A PATCH corrects one log. No automated taste-drift detection. |
| T09 | [Concurrent retries](tests/test_postgres.py) submit an answer 100 times and verify it collapses to one. |
| T10 | [Temporary preferences](tests/test_missions_postgres.py) expire at publication. [First forecasts](tests/test_diary_postgres.py) use lasting taste. General genre requests remain limited. |
| T11 | [Forget boundaries](tests/test_profile_postgres.py) and [resume](tests/test_missions_postgres.py) protect current scoring. Historical reports preserve their original aggregates. |
| T12 | [Cold start](tests/test_scoring.py) and [missing forecasts](tests/test_diary_postgres.py) leave unknown fit null. |
| T13 | Open. Structured [focus and exclusion controls](tests/test_specialists.py) cannot clarify arbitrary similarity requests. |
| T14 | Partial. [Constraints](tests/test_missions.py) can produce a short or empty response. No free-text violence or suspense verification. |
| T15 | Partial. [Movie identity](tests/test_movies.py) separates remakes and handles missing metadata. Browser fallback artwork remains untested. |
| T16 | [Specialists](tests/test_specialists.py) merge contributions and reject fabricated evidence. |
| T17 | [Scoring](tests/test_scoring.py) handles order, duplicates and ties by ID. Artwork is outside scoring. |
| T18 | [Exclusions](tests/test_scoring.py) remove blocked IDs. Reserved H08 also exercised exclusions with prior viewing IDs. |
| T19 | [Mock descriptions](tests/test_missions_postgres.py) contain hostile instructions. The structured catalogue path ignores them. No live prompt-injection experiment. |
| T20 | [Mock gateway failures](tests/test_gateway.py), [reservations](tests/test_gateway_postgres.py) and catalogue failures exercise bounded recovery. External account billing was outside this run. |
| T21 | [Crash injection](tests/test_diary_postgres.py) after SQL flush rolled back publication. Expiring the lease and resuming preserved three fixture calls and one forecast. |
| T22 | [Concurrent ticks](tests/test_schedule_postgres.py) protect one slot and isolate manual work. |
| T23 | [Scheduler tests](tests/test_schedule_postgres.py) cover pause, catch-up, superseded retries and cancellation. OS task installation remains unverified. |
| T24 | [Ridge tests](tests/test_ridge.py) cover constant labels and constant fit. No claims about a genre-skewed population. |
| T25 | [Target exclusion](tests/test_ridge.py) and [late corrections](tests/test_diary_postgres.py) protect training inputs. User-supplied features can still contain hindsight. |
| T26 | [Reversed pacing](app/evaluation/DEVELOPMENT.md) preserved error. Coefficient reversal is possible, so personalization remains inconclusive. |
| T27 | [Freshness tests](tests/test_schedule_postgres.py) expire stale feed claims and tolerate feed failure. |
| T28 | Partial. [Specialist evidence](tests/test_specialists.py) and recorded contributions support deterministic explanations. No generated explanation judge. |
| T29 | Partial. [Local preview](tests/test_missions.py) and [check-ins](tests/test_check_in.py) need no model. Broken image rendering awaits the UI. |
| T30 | Open for exports. There is no saved evaluation export or fitted model cache. [Saved replay](tests/test_predictions_postgres.py) preserves historical aggregates. Current answer deletions affect rebuilt memory. |

## Follow-up at API 0.11.0

One opt-in Gemini 3.1 Flash-Lite request selected Sci-Fi with speculation for the fictional signal_mystery brief. The default was investigation. The graph ran the selected specialist over five simulated catalogue records, retained three supported matches and ranked them locally. The real model call took 4,525 ms and reported 85 input and 22 output tokens. The movie catalogue was intercepted and the database disposable. No real-world ranking or personal accuracy claim follows from this check.

The [routing tests](tests/test_mission_routing_postgres.py) exercise the SDK with mocked responses. Manual and scheduled briefs can share the same model budget. The original retrieval measurements remain historical. The new optional route requires separate evaluation.

## Backend verification at API 0.12.0

The local PostgreSQL suite passed 292 tests including [the pre-UI journey](tests/test_backend_journey.py). The migration check covered revision 0003 through 0009 with an existing synthetic rating and pacing answer. Both survived. An empty 0009 returned to 0008 and upgraded again. Reversal refused to drop new scene feedback. The fresh schema matched the ORM.

- Live TMDB title search returned four candidates. The selected details matched the ID and included runtime, five cast names and a backdrop.
- A timed local one-shot process executed at a real UTC schedule boundary with an isolated database. Its India origin and runtime filters returned three supported cards with three posters in eleven catalogue calls. The manual and automatic run counts were one each with zero reported displays. No recurring OS job or cloud trigger was installed. Laptop-off operation remains unverified.
- Initially a live three-specialist manual run exhausted twelve calls before loading image configuration. The revised cold-cache path leaves room for configuration. A live recheck encountered a retryable 502. A fresh run then returned five cards with five posters, both feeds available and all three specialist traces within twelve calls. These checks used no LLM.
- T02, T03 and T05 now have structured moment cues, admiration and interruption minutes. T15 and T29 cover safe poster URLs and a local fallback in the API. At 0.12.0 the browser experience was still untested. The backend does not parse arbitrary similarity or safety requests, infer unknown movie attributes or produce evaluation exports. The earlier retrieval benchmark was not rerun.

## Discovery verification and remaining work

API 0.13.0 and the local discovery client passed 296 backend tests, nine frontend unit cases and eight Chromium journeys. The browser suite uses intercepted API responses. A separate local HTTP check connected the production Next.js server to FastAPI, LangGraph and disposable PostgreSQL with a simulated catalogue. It verified temporary context, both signal feeds, a targeted swap, display ownership and a local dismissal. Migration 0009 remains current.

Keep this single-owner API private. Live recommendation quality, sustained background operation and broader accessibility testing remain open. Collect prospective observations before making personal quality claims.
