# CINEXIS backend

Backend for [Slice 1](../CINEXIS-SLICE-1.md). Search for a film, confirm the right release, log a viewing, answer optional questions and browse watch history. No frontend or AI credentials are required. Use only on localhost. This build has a single local owner and no authentication.

## Run from the project root

Use Python 3.13 and [uv](https://docs.astral.sh/uv/). All paths are relative, so the project folder can be renamed. Stop any running processes before moving it. If the virtual environment retains old absolute paths after a move, recreate it with `uv venv --clear .venv` from the backend directory and run `uv sync --locked` again.

~~~powershell
Set-Location backend
uv sync --locked
uv run uvicorn app.main:app --host 127.0.0.1 --reload
~~~

Open [interactive API docs](http://127.0.0.1:8000/docs). Try GET /health and GET /check-in/questions with finished and stopped. These routes work without PostgreSQL. GET /ready and saved viewings return 503 while the database is unconfigured.

## Connect the catalogue and database independently

1. Use the Git-ignored `backend/.env` file. If missing, use `.env.example` as a reference. Set `DATABASE_URL` to a dedicated development PostgreSQL URL. A Neon URL using postgresql:// and sslmode=require works with the driver configuration. Keep credentials out of source control.
2. For a pooled connection, set MIGRATION_DATABASE_URL to the direct endpoint for the **same** database. Otherwise Alembic uses DATABASE_URL.
3. From backend, run `uv run alembic upgrade head` and restart the API. GET /ready checks connectivity and the expected tables. Startup never creates or upgrades tables by itself.
4. For [TMDB authentication](https://developer.themoviedb.org/docs/authentication-application), add the raw **API Read Access Token** as `TMDB_READ_ACCESS_TOKEN` in the same file. Omit the Bearer prefix. Restart after changing environment values. Search and details need this token even when the database is offline. Manual viewing logs only need PostgreSQL.

### Try the catalogue in /docs

1. Open `GET /movies/search`, click **Try it out** and enter a title in `query`. Optional parameters are `year`, `language` (e.g. hi-IN) and `page`. Language controls the display translation. Compare original titles, release years and posters. Two versions with the same title remain separate.
2. Copy the chosen `tmdb_id` to `GET /movies/{tmdb_id}` to inspect runtime, genres, directors, cast and artwork. If configuration or artwork is unavailable the API supplies `/movies/placeholder.svg` for missing posters. A client should also use it on image download errors.
3. Send `POST /viewings` with that ID and no title, for example `{"tmdb_id":157336,"status":"finished","rating":9}`. The first save verifies the ID and stores the English display label (original title fallback), release year and verification time. Later viewings of this ID use the stored label and require no TMDB access. Browsing by itself writes nothing.
4. Open `GET /viewings` to recover a viewing UUID. Use that UUID with the answers endpoint below. Reusing the film ID creates a new viewing each time unless you also supply the same viewing UUID.

Provider errors are distinct from empty results. A missing or rejected token returns 503, a missing movie 404, an exhausted quota 429, invalid upstream data 502 and a timeout 504. No lookup sends ratings or private answers. Search text is sent to TMDB, so enter film titles only.

**Credits.** This product uses the TMDB API but is not endorsed or certified by TMDB. Follow the [attribution requirements](https://developer.themoviedb.org/docs/faq) when adding the frontend, including the approved TMDB logo. The backend returns [image URLs](https://developer.themoviedb.org/docs/image-basics) without downloading posters. Check applicable retention and reuse terms before any wider catalogue storage or training.

### Try a check-in

In a second PowerShell window, log a viewing and record a feeling.

~~~powershell
$api = 'http://127.0.0.1:8000'
$body = @{ id = [guid]::NewGuid().ToString(); title = 'Sample Film'; status = 'finished'; rating = 8.5 } | ConvertTo-Json
$view = Invoke-RestMethod -Uri "$api/viewings" -Method Post -ContentType 'application/json' -Body $body
$view.remaining_questions
$answer = @{ choices = @('predictable', 'satisfying'); impact = 'helped' } | ConvertTo-Json
Invoke-RestMethod -Uri "$api/viewings/$($view.id)/answers/ending" -Method Put -ContentType 'application/json' -Body $answer
Invoke-RestMethod -Uri "$api/viewings/$($view.id)"
~~~

| Method and path | Contract |
|---|---|
| GET /check-in/questions?status=finished | Preview available question IDs, options and selection rules. |
| POST /viewings | Supply exactly one of title or tmdb_id and a watching, stopped or finished status. Optional rating from 1 to 10 in half steps. Optional watched_at with timezone. Supply your own UUID for retry safety. Omit it for a fresh server-generated ID. |
| GET /viewings | Most recently recorded first, with optional tmdb_id, offset and limit (1–100). Answers stay in the individual viewing response. |
| GET /viewings/{viewing_id} | Read saved answers and remaining questions. A null suggested_question_id ends the guided prompts. Every question is optional. |
| PUT /viewings/{viewing_id}/answers/{question_id} | Submit or replace choices. Send impact only for a segment. Identical choices in a different order preserve the revision. A changed answer replaces the current value and increments the revision. |

A different payload with the same viewing UUID returns 409. A rewatch gets a new UUID. Answers are current values with a revision counter. Migration 0002 leaves prior manual titles unlinked. Migration 0003 preserves existing answers and adds profile versioning. Historical answer snapshots remain separate from the current answer state. See the viewing corrections and scheduled discovery sections below.

## Personal memory

**Try it without credentials.** Open [Swagger UI](http://127.0.0.1:8000/docs), expand **Personal memory → POST /profile/preview**, then choose **Try it out → Execute**. The included example has two viewings with conflicting pace choices and one positive response to an ambiguous ending. Change fast to slow and run again. The pacing status moves from conflicted to consistent. Preview uses the request alone, saves nothing and returns a null version. Its sample viewing IDs identify positions in the input.

You can also send a short custom example.

~~~json
{
  "viewings": [
    {
      "status": "finished",
      "answers": {
        "liked": {"choices": ["pacing"]},
        "pacing": {"choices": ["slow"]},
        "ending": {"choices": ["ambiguous"], "impact": "helped"}
      }
    }
  ]
}
~~~

**Use saved evidence.** Apply `uv run alembic upgrade head` to the development database first. Open a viewing's remaining questions, choose the relevant question ID and submit answers with the existing PUT route. Read `GET /profile` to see the current result, including the source viewing, question, revision, timestamp and reason. Read the source viewing to see the original response.

| Dimension / question ID | Choices, ordered from low to high |
|---|---|
| psychological_tension | gentle, moderate, intense |
| narrative_complexity | straightforward, layered, complex |
| pacing | slow, steady, fast |
| emotional_intensity | restrained, moderate, intense |
| ending_ambiguity | resolved, partly_open, open |

Each optional check-in also accepts `depends`. The ending questions require a finished viewing. Overall ratings, rewatch intent and a scene feeling such as confusion do not by themselves establish a preferred level. Liking the pacing prompts a question about which pace worked. Stopping because a film was too slow counts against that pace without implying a preference for fast films.

| Operation | Effect |
|---|---|
| GET /profile | Recompute all five dimensions using current answers and explicit choices. |
| PATCH /preferences/pacing with `{"choice":"fast"}` | Explicitly set the pace while retaining opposing observations. |
| PATCH /preferences/pacing with `{"choice":null}` | Remove the correction and return to the eligible evidence. |
| DELETE /preferences/pacing | Remove the correction and exclude all earlier answers from this dimension. Diary entries remain visible. Only answers created after the reset can contribute again. Editing an older answer does not reactivate it. |
| DELETE /viewings/{viewing_id}/answers/{question_id} | Erase that source answer and all its contributions. The viewing and other answers remain. |

For protected edits, send the version returned by `GET /profile` as `?expected_version=7` on an answer PUT/DELETE or preference PATCH/DELETE. A stale version returns 409. Reload the profile before deciding whether to reapply the edit. Without this guard, the latest accepted edit wins.

Evidence count measures distinct viewings, including unclear observations. Supporting and opposing counts are relative to a selected level. When there is no selected level, inspect the individual observations. One supporting viewing is provisional, two agreeing viewings are consistent, and opposing choices remain conflicted unless you pick an explicit preference. These are rules for inspecting evidence, not calibrated probabilities. Version 1 of the rules rebuilds from the current answers on each read. The profile version advances once per changed answer, correction or effective reset.

**Migration caution.** Rolling back 0003 discards the explicit corrections and forget boundaries. Use rollback tests only on disposable data. Keep the current schema when preserving a real profile.

## Local scoring and audience baselines

**Upgrade the development schema to 0009** with `uv run alembic upgrade head` before using readiness and saved workflows. Migration 0004 added predictions, 0005 added the shared inference ledger, 0006 added missions and LangGraph checkpoints, 0007 added scheduling and recommendation events, 0008 added corrections and the discovery diary, and 0009 adds scene cues, minutes and dismissal reasons. Rolling back drops the corresponding records. Preview endpoints require no database, catalogue or model credentials.

In [/docs](http://127.0.0.1:8000/docs), expand **Taste scoring**. Run `POST /shortlists/preview` with its example. The first candidate matches on pacing and partially matches on tension. Its fit is 0.8333 over two of five dimensions. Change the history's preferred pace to fast and candidate 302 moves up. IDs in preview and shortlist requests are caller-supplied. These local calculations never verify IDs or fetch movie features.

| Endpoint | Purpose |
|---|---|
| POST /shortlists/preview | Supply history, candidates and optionally seen IDs, exclude IDs and limit. No writes. |
| POST /shortlists | Supply candidates, exclude and limit. Use stored preferences and automatically remove linked viewings of any status. Manual title-only entries cannot be matched reliably. |
| PUT /predictions/{tmdb_id} | Freeze one first-watch estimate for a selected movie. Send the same features and audience as the shortlist entry, omitting tmdb_id from the body. Pass `?expected_version=` with the shortlist profile_version for a protected first write. |
| GET /predictions/{tmdb_id} | Inspect the historical fit, coverage, audience, versions and timestamp. Profile edits never rescore that record. |
| POST /evaluations/audience/preview | Retrospective comparison on up to 500 unique first-watch rating pairs. The built-in synthetic example has raw MAE 1 and calibrated MAE 0. |
| GET /evaluations/audience | Compare frozen audience ratings against later eligible first logs. Only labels available before each prediction can enter its calibration. |

Use **self-authored or otherwise permitted** whole-film features. Use a concrete choice from the dimension table above, optionally with reliability from 0 to 1 (default 1). Omit unknown levels. An optional permitted audience average is on the 1–10 scale. A personal fit in [0,1] measures compatibility. It has no interpretation as a rating or probability. The 50-candidate maximum applies before deduplication. Identical IDs with conflicting inputs return 422. Personal matches come first, ordered by fit, then coverage. Audience-only and unscored entries follow. Smaller IDs win ties. The result contains up to five entries.

For a real prediction, choose an unseen movie ID from search. The following prediction PUT body contains illustrative values.

~~~json
{"features":{"pacing":{"level":"slow","reliability":0.8}},"audience":7.4}
~~~

An unknown film requires TMDB verification. Only the film lookup goes to TMDB. Successful writes store the verified movie, feature inputs, optional audience rating and aggregate estimate. A matching retry returns the original even after viewing. Changed input, a previously logged movie without a forecast, a stale first write or an entirely unscorable request returns 409. For a meaningful outcome, log the same ID once after watching with status finished, rating and an accurate timezone-aware watched_at. Later rewatches cannot fill gaps in the first log.

The report skips missing outcomes and invalid chronology. Calibration fits a line per held-out film after three training examples with varying audience scores. Compare the two paired errors on the same films. An empty comparison returns null errors. A small or synthetic cohort demonstrates mechanics only. The separate Ridge experiment uses compatibility measured by the existing scorer.

### Evaluate personal rating estimates

Run `uv sync --locked` in backend. API 0.9.0 adds a read-only scikit-learn experiment. Use migration 0009 with API 0.13.0.

| Entry point | Data and behaviour |
|---|---|
| POST /evaluations/ridge/preview | Up to 40 distinct first watches on a 1–10 scale. The Swagger example runs without PostgreSQL. The retrospective split rebuilds taste without the evaluated film. |
| GET /evaluations/ridge | Expanding time prefixes on frozen estimates and first linked logs. No current profile, new predictions or model writes. |
| `uv run --locked python -m app.evaluation` | Prints a synthetic rating report and ten development retrieval comparisons as JSON. No network, credentials, personal history or reserved evaluation cases. |

Read the [fixed comparison rules](app/evaluation/PROTOCOL.md) and [development results](app/evaluation/DEVELOPMENT.md). Compare paired MAEs on identical targets. Missing evidence yields null forecasts with skip reasons. The ledger contains no frozen zero-shot LLM ratings. No provider is called. Evaluation never changes live ranking.

## LLM gateway

From backend run `uv sync --locked` after updating dependencies. The standalone gateway endpoints suggest a tool for a fixed fictional film brief. Saved missions can now use the same adapters to select and run a permitted discovery strategy. The gateway has no diary access. Movie ranking remains local.

| Route | Try it in /docs |
|---|---|
| GET /gateway/status | Inspect provider configuration and application caps without sending anything. Eligibility does not check account billing, connectivity or current quota. |
| POST /gateway/preview | Use `{"provider":"gemini","case":"locked_room","scenario":"success"}`. Exercises the SDK through an offline HTTP transport with a dummy credential. Also accepts groq and deepseek. |
| POST /gateway/route | Send `{"case":"first_contact"}` for local routing. A model request requires explicit use_model true and server eligibility. |

Preview scenarios include success, invalid_json, unsupported, refusal, rate_limit, exhausted and transient. The latter simulates an outage followed by a successful retry. A simulated response always has simulated=true. Cases are locked_room, first_contact, overlooked, private_context and exact_filter. The last two always stay local. No endpoint accepts free text, model names, tool instructions or credentials.

**Optional live routing.** Leave both FREE_ONLY flags false unless the corresponding account has been verified to prevent all paid spending. An API key alone cannot establish this. Check [Gemini billing](https://ai.google.dev/gemini-api/docs/billing), [Gemini model pricing](https://ai.google.dev/gemini-api/docs/pricing) and [Groq account limits](https://console.groq.com/docs/rate-limits). The only eligible model IDs are `gemini-3.1-flash-lite` and `openai/gpt-oss-20b`. DeepSeek uses a fixture exclusively given its [metered pricing](https://api-docs.deepseek.com/quick_start/pricing).

Use backend/.env and the names in .env.example. For a verified free-only provider, set its key and corresponding FREE_ONLY flag, migrate the database and restart. Keep the limits at 1 for a single attempt. With explicit permission to send the synthetic example, use `{"case":"locked_room","provider":"gemini","use_model":true}`. Reset the flag to false and restart after an isolated test. Never send private data to a provider.

Daily and minute ceilings count reservations over rolling 24-hour and 60-second windows per provider and database. Quota from other applications is invisible. Limit zero disables live use. For /gateway/route the default request budget is one attempt. At most two attempts are configurable, including any retry or fallback. Omitting provider allows automatic selection in Gemini then Groq order. Refusals and malformed answers stop immediately. Provider timeouts, unavailable quotas or missing accounting return a labelled local result. A blocked or failed route never reports a completed specialist. The ledger contains no prompts, raw provider messages, keys or check-in data. Dropping the ledger resets the counters, so avoid downgrades against an active account.

## Optional model routing for discovery

Optional model routing was introduced in API 0.12.0 and remains available in 0.13.0. GET /missions/briefs lists three fictional prompts, each with two strategies. Try `POST /missions/preview` with `{"routing":{"brief":"signal_mystery"}}`. The local default selects investigation and returns fixture IDs 301 and 302. Preview rejects live opt-in. No credentials are required.

| Brief | Local default | Permitted alternative |
|---|---|---|
| signal_mystery | Investigation thriller | Speculative science fiction |
| forgotten_case | Hidden Gems | Investigation thriller |
| lost_transmission | Speculative science fiction | Hidden Gems |

For a saved mission, use `POST /missions` with the same body and a fresh client UUID in `id`. Add year, language, runtime, exclusions, context or observations as usual. The brief supplies intent. Do not combine it with manual agents, an explicit focus or another intent. Ordinary filters and explicit specialists bypass model routing.

To request one model choice on a verified free-only project, use `{"routing":{"brief":"signal_mystery","provider":"gemini","use_model":true}}`. This also works inside the mission template of PUT /autonomy. An enabled schedule with this option can request one model decision per new due slot. Leave it off for local routing. Both processes need the same database for shared limits. Only server-owned fictional text and the allowed strategies go to the model. The selected brief can be inferred from that text. No user text, profile, catalogue results or watch history go to inference. TMDB still receives ordinary discovery parameters.

Check `routing.mode`, `routing.reason`, `routing.attempts` and `routing.skipped`. A live decision selects a strategy. Check the graph trace separately to see if it found a movie to inspect and actually ran a specialist. A refusal, disallowed choice, missing opt-in or depleted budget uses the local default and marks degraded mode when a model was requested. Retries reuse the persisted choice. If an earlier process may have sent a request but lost its decision, recovery uses the local default with `routing_interrupted`. No mission retries an uncertain model call. The first-choice decision does not write memory or affect the scoring formula.

## Manual discovery with LangGraph

Run `uv sync --locked` from backend. In [/docs](http://127.0.0.1:8000/docs) open **Manual discovery → POST /missions/preview**. Execute the built-in example. The fictional detective films are ranked using the supplied sample check-in. Change the preferred pace from slow to fast to reverse their order. No API key, PostgreSQL or live model is used in preview. Fixture IDs are placeholders.

| Path | Behavior |
|---|---|
| POST /missions/preview | In-memory graph with fictional catalogue, optional sample history and seen IDs. |
| POST /missions | Synchronous TMDB discovery with PostgreSQL checkpoints. Supply an id UUID and reuse the entire body on retry. A changed body under the same ID returns 409. |
| GET /missions/{id} | Read the saved status, attempt count, catalogue calls and last published trace or results. |
| POST /missions/{id}/resume | Continue a paused, retryable or expired mission. Concurrent active resume returns 409. |
| POST /missions/{id}/cancel | Prevent further tool calls and publication. An in-flight HTTP request may still finish. Terminal requests return the stored report. |

For a saved mission configure TMDB and a dedicated PostgreSQL database. Apply all migrations through 0009 first. Migration 0006 introduced the checkpoint tables. Migration 0006 owns the tables missions, checkpoints, checkpoint_blobs, checkpoint_writes and checkpoint_migrations in the application schema. Use a separate schema if another application already owns those names. A downgrade removes those tables and recovery history.

To try recovery, generate an ID with `[guid]::NewGuid()` in PowerShell. Replace the example UUID below and submit to POST /missions. When status is paused, restart the API and call the resume endpoint with the same UUID. A nonempty discovery page allows a pause before the first details request. Inspect the trace for one search. An empty page completes immediately.

~~~json
{
  "id": "00000000-0000-4000-8000-000000000006",
  "intent": "investigation",
  "original_language": "ko",
  "year_to": 2010,
  "max_runtime": 120,
  "pause_after_search": true
}
~~~

**Intent** accepts filters, thriller, investigation, specialists or brief. Filters bypasses all policies. Thriller requires a verified Thriller genre. Investigation additionally requires a supported investigation keyword. Year bounds and maximum runtime are inclusive. Missing evidence for a requested constraint excludes the film. Send an exclude list of IDs or limit from 1 to 5. The optional observations array uses the existing shortlist candidate format. It can enrich verified matches with permitted self-authored features or audience ratings. It cannot nominate films.

The workflow reads a single [TMDB Discover](https://developer.themoviedb.org/reference/discover-movie) page and inspects up to nine distinct non-excluded IDs. All calls including retries draw from a budget of 12 across three execution attempts. Each attempt has a 90-second deadline checked before calls and publication. TMDB errors can leave a retryable mission. Scheduled execution requires the separate local tick command. Inspect status and reason even on HTTP 200. Completed reports store the ranking at publication. Since API 0.10.0 publication also freezes eligible first forecasts in the same transaction. The web client reports qualifying card exposure separately. Watching and feedback require user input.

### Selecting specialists and temporary preferences

Try this fictional example in POST /missions/preview. For a saved request use observations instead of preview history and seen. Saved missions read your profile and linked watches at publication.

~~~json
{
  "agents": ["thriller", "sci_fi", "hidden_gems"],
  "max_runtime": 120,
  "history": {"viewings": [{"status":"finished","answers":{"pacing":{"choices":["slow"]}}}]}
}
~~~

Glass Ledger receives three endorsements and one pacing comparison. Each movie has one fit score. The contributors map lists verified references per agent, while contributions and skipped explain the actual scoring arithmetic. specialist_versions records only executed policies.

- Without agents or intent the default is Thriller. Providing agents defaults to specialists, where any selected policy can nominate a film. Select one to three distinct names. The filters intent conflicts with agent selection.
- Explicit thriller or investigation intent requires Thriller support even when other agents agree. Optional sci_fi_focus requires Sci-Fi support and a matching keyword. Choose speculation, relationships, world_building or spectacle. A Sci-Fi genre alone supports only a general Sci-Fi request.
- Hidden Gems compares positive vote counts for at least three unique films passing the common detail filters before seen suppression and specialist decisions. Only counts strictly below the median qualify. The reference is this small inspected pool. Votes provide no evidence of personal fit, obscurity across the full catalogue or quality.
- To try a temporary override add `"context":{"preferences":{"pacing":"fast"},"expires_at":"2031-06-01T18:30:00Z"}` using a future timestamp with a timezone. It applies only to this mission before the cutoff. At or after expiry the scorer uses the current profile. Expiry does not erase historical inputs or reports. Context never updates the profile.
- Graph manual-2 inspects the pool before evaluating specialists. Existing completed reports remain readable. Finish any manual-1 runs on their original version before updating. Resuming incompatible saved work returns 409. Scheduled discovery and the updated mission reads require migration 0009.

This milestone uses structured controls, deterministic routing, three rule-based specialists and local scoring. It does not send a prompt, profile or check-in to a model. TMDB receives only discovery parameters and detail IDs. Genre alone cannot identify a person's desired pace or a movie's tension level. An unscored item remains labelled. The results are bounded by page coverage and keyword availability.

## Local scheduled discovery

The scheduler is off by default. Run `uv sync --locked` and `uv run alembic upgrade head` in backend against a dedicated development database. Both the API and job read backend/.env. Keep the API on localhost. The job needs PostgreSQL and a TMDB read token for saved discovery. Model routing is off by default and requires explicit opt-in.

1. Read GET /autonomy. PUT /autonomy replaces the configuration using the current revision. This example enables daily discovery at 19:00 in India on a fresh database.

~~~json
{
  "revision": 0,
  "settings": {
    "enabled": true,
    "timezone": "Asia/Kolkata",
    "local_time": "19:00",
    "mission": {"agents":["thriller","sci_fi","hidden_gems"],"max_runtime":120}
  }
}
~~~

2. From backend, run `uv run --locked python -m app.scheduling` for one due check or add `--watch` to repeat checks every minute. Stop with Ctrl+C. Alternatively use Windows Task Scheduler to start the absolute path of backend/.venv/Scripts/python.exe with arguments `-m app.scheduling` and the backend folder as Start in. Repeat every five minutes. Update the paths after renaming the project. The API process can be stopped. The computer must be running.
3. GET /autonomy shows the UTC cursor and latest scheduled mission ID. GET /autonomy/latest returns the last completed automatic report. Run Now uses POST /missions with the mission object and a new client UUID. It works while automation is paused and leaves the cursor alone. Cancel either kind with POST /missions/{id}/cancel.
4. To pause or resume, PUT the current revision and full settings with paused true or false. Save the revision from the response. A stale edit returns 409. Set enabled and paused both false to disable. Replacing the schedule or template cancels unfinished automatic work and plans the next future slot. For weekly runs add `"frequency":"weekly","weekday":0` for Monday through 6 for Sunday.
5. POST /missions/{id}/events with `{"kind":"shown","tmdb_id":301}` only when that film from the published results actually appears. Use the real returned ID. Dismissals without a reason, already_seen and never_show_again suppress in both modes. A wrong_mood or unavailable dismissal is local to its report. Shown films are suppressed only in scheduled results. These records persist. GET /activity/daily accepts an optional YYYY-MM-DD day in the configured timezone. It counts missions started that day, their current outcomes and lifetime reservations, and events recorded that day.

A missed series becomes one latest due slot. A retry for older work yields to a newer due slot. A pause can stop the next reservation or publication. An in-flight HTTP request may finish. Only scheduler checks can resume scheduled work. The three-attempt and twelve-call limits still apply. A repeated daylight-saving time runs once at its first occurrence. A missing time moves forward by the clock gap.

Optional `signals_region` in a saved mission or template, for example IN, requests [daily trending](https://developer.themoviedb.org/reference/trending-movies) globally and [now playing](https://developer.themoviedb.org/reference/movie-now-playing-list) for that region. Up to one ID per feed gets early inspection within the nine-detail limit. These two additional calls share the ordinary budget. Every candidate still needs verified details. Feed errors are labelled unavailable. After 24 hours a signal becomes stale and loses its list of matching IDs. These signals do not establish viewing availability or personal fit.

## Viewing corrections and discovery diary

Apply migration 0009 before running API 0.13.0. Downgrade to 0007 refuses to discard edited viewing metadata, new event data or diary rows. Back up a personal database before any migration.

1. Publish a saved manual or scheduled mission. For returned movies with observations and either an audience rating or lasting personal fit, publication freezes the first available estimate per film. Temporary preferences only affect the mission ranking. Existing predictions stay fixed. Unscored films without audience data have no new forecast. Previews and old reports create none.
2. Read `GET /missions/{id}/diary` for each card's rank, fit, coverage, first prediction available at publication, reported events and optional viewing. Reading does not mark a display. Use `POST /missions/{id}/events` with the actual returned ID and optionally a position from 1 to 5 on the first shown receipt. Repeating a shown receipt with a different position returns 409. Saved and ignored are also explicit event kinds. Neither suppresses a film by itself. Silence is unknown.
3. After display, `PUT /missions/{id}/diary/{tmdb_id}` with `{"revision":0,"knew_before":false}` records prior familiarity. This is a full replacement. Each change returns the updated diary and increments this note's revision.
4. Create a viewing with the same TMDB ID. Use `PATCH /viewings/{viewing_id}` with `{"revision":1,"status":"finished","rating":8.5}` to finish that watch. Include an accurate, timezone-aware watched_at for evaluation. Omitted fields stay unchanged. Null clears rating or watched_at. A new viewing UUID records a rewatch. Set check_in_dismissed true to hide remaining questions or false to restore them.
5. A status change that invalidates existing answers returns 409. Review those answers first. Delete them explicitly or include `discard_incompatible_at_version` with the current GET /profile version to discard incompatible answers in the same edit. A stale conflicting revision requires a reload. An exact repeat is safe.
6. On the same diary PUT send `{"revision":1,"knew_before":false,"viewing_id":"<viewing UUID>","surprise":"better","mismatch":"Quieter opening","reaction":"The ending worked."}` after replacing the placeholder. The watch must match the film and cannot predate the reported display. One watch can be attributed to one mission. Surprise accepts better, as_expected or worse. Mismatch and reaction are limited to 240 and 500 characters. Send only the current revision to clear that note and detach the watch. The viewing and events remain.
7. Structured answers update the profile. Diary text stays out of scoring, evaluation and provider calls. The diary reads the current linked rating. Saved evaluation independently uses the first recorded log per film. After a correction, it excludes that label from training on earlier predictions. Previous values are unavailable.

Review the [backend audit](SLICE-1-AUDIT.md) and [reserved results](app/evaluation/FINAL.md). The CLI still runs development examples only.

## Library in API 0.14.0

GET /viewings accepts optional status and title filters alongside tmdb_id, limit and offset. Title matches a case-insensitive literal substring using the database locale. Results remain in descending recording order. GET /missions/discover adds a saved flag for each card's owning mission. Existing 0009 databases need no schema changes.

A PATCH /viewings/{id} that would invalidate saved answers returns HTTP 409 with a structured detail containing code incompatible_answers, questions and profile_version. Review the affected question IDs before explicitly supplying discard_incompatible_at_version. Other conflicts still require review of the latest record. No automatic deletion occurs.

## Check-in responses in API 0.15.0

POST /viewings, GET or PATCH /viewings/{id} and answer mutations now return answered_questions for editing and preference_summary for all five taste dimensions. The summary has current levels, uncertainty, contradiction flags and counts. It excludes private text, other viewings' answers and predictions. It is derived when reading a viewing detail. No new database tables or migration are needed. Dismissed check-ins return no question templates until reopened. Existing answers are preserved.

The guided path prioritizes conflicted, unknown and provisional levels among the aspects the viewer raised. Consistent and explicitly set levels remain manually accessible. A finished film can still get a question about its actual ending. The question set stays at version 2. Use the current profile_version as expected_version for each answer PUT or DELETE. After HTTP 409 reload before submitting another change.

## Taste profile in API 0.16.0

GET /profile and successful PATCH or DELETE /preferences/{dimension} responses include forgotten_through and a sources object keyed by viewing UUID. Each retained source supplies title, optional TMDB ID, optional watch time and recording time. Multiple dimensions can reference the same source. The profile omits private scene cues and ratings. Preview and internal scoring keep the smaller profile shape.

The browser proxy requires expected_version on each preference write. Direct API clients should also supply it to protect against stale edits. There is no schema change in this release.

## Before connecting a client

API 0.16.0 requires migration 0009. Apply it with `uv run --locked alembic upgrade head` and check GET /ready. Use only a trusted local interface. This single-owner backend has no login. Keep credentials, TMDB access and model policy on the server.

| Operation | Contract |
|---|---|
| GET /missions | Newest first. Optional status and scheduled filters. Pagination uses limit 1–100, default 20, and offset starting at 0. Each summary links to GET /missions/{id} without exposing its request or diary. |
| GET /missions/discover | Latest completed manual and scheduled shortlists, nullable independently. Applies targeted replacements, logged films and dismissals. Each visible card has its owning mission_id, original position, matching signals, shown and saved flags. Reading records no impressions. |
| GET /missions/saved | Most recent explicit save per movie, newest first. Same pagination. Saves are historical receipts and can include watched films. |
| POST /missions/{id}/replacement | Supply `{"id":"<new UUID>"}` with an actual UUID. One manual alternative reuses the original strategy, filters, observations and context expiry. It excludes every source card, makes no model request and leaves the schedule unchanged. Retry with the same replacement UUID. Include replace_tmdb_id for a persistent slot swap. Use the root UUID in the path and send events to the returned card owner. A stale target or concurrent active swap returns 409. Empty alternatives keep the original card. |
| POST /missions/{id}/events | Optional dismissal reason wrong_mood, unavailable, already_seen or never_show_again. The first receipt is immutable. Conflicting retries get 409. A shown receipt still suppresses scheduled repeats independently. |
| POST /missions or saved schedule template | Optional origin_country accepts two uppercase letters and requires matching detail evidence. Original language remains separate. Set diversify_languages true to prefer a new known language only among ties. rank_before_diversity exposes the original order. |
| GET /viewings/{id} and answer writes | question_version 2, profile_version and learning show current contributions for this viewing. A saved answer can have no lasting effect. The check-in response omits the forecast. |

Cards include poster_url, poster_is_placeholder, countries, fit_label and coverage. Use /movies/placeholder.svg on image loading failure. The [TMDB configuration](https://developer.themoviedb.org/docs/image-basics) request counts towards the twelve-call mission limit. With both feeds, poster paths in search and a cold cache, up to eight films are inspected to leave a slot for configuration. A failed configuration lookup does not discard candidates. The shortfall field is the requested limit minus the returned count. Inspect rejected and signals for details. Missing movie features remain unknown. No audience ratings or taste attributes are inferred from genres or posters.

Check-in questions now include admiration, viewing_context and a user-chosen moment. Finished films add first_half, turning_point and climax. Follow accepts_scene for optional minute (integer 0–1000) and scene_cue (1–180 trimmed characters). Send choices and any cue, minute and impact together on PUT. Omitting a previously supplied optional field clears it. The scene cue stays in the viewing answer. Do not send it to inference or analytics. Revision 0009 refuses to downgrade while newer answer content or dismissal reasons exist.

## Backend delivery order

1. **Catalogue and check-ins** — verify a search, a detail lookup, a manual viewing, a linked viewing, a rewatch and contradictory feedback. Synthetic transport tests cover this flow. Live TMDB and Neon checks need local credentials.
2. **Evidence before inference** — the five-dimension profile now replays retained observations, protects versioned edits and keeps corrections separate from the viewing diary. Test the no-save preview or the PostgreSQL integration suite.
3. **Scoring and evaluation** — local fit, frozen first estimates and two audience baselines are available. Ridge estimates and a development retrieval benchmark are available for offline evaluation.
4. **Gateway and agent workflows** — optional routing of fictional briefs can drive a manual LangGraph discovery mission. Opt-in local scheduled discovery uses the same mission execution service.

## Development checks

~~~powershell
uv run ruff check .
uv run ruff format --check .
uv run pytest -q
~~~

PostgreSQL tests skip unless the process environment includes TEST_DATABASE_URL. For a full run use a **disposable test database** separate from personal data. From the backend directory, in a separate shell with TEST_DATABASE_URL set, run the following. These tests insert synthetic viewings.

~~~powershell
$env:DATABASE_URL = $env:TEST_DATABASE_URL
$env:MIGRATION_DATABASE_URL = $env:TEST_DATABASE_URL
uv run alembic upgrade head
uv run alembic check
uv run pytest -q
~~~

The CI job uses an isolated PostgreSQL service. Development credentials are unnecessary. Use migrations/versions for schema changes. See [FastAPI testing](https://fastapi.tiangolo.com/tutorial/testing/), [SQLAlchemy sessions](https://docs.sqlalchemy.org/en/20/orm/session_basics.html) and [Alembic](https://alembic.sqlalchemy.org/en/latest/tutorial.html).
