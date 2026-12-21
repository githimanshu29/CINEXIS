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

A different payload with the same viewing UUID returns 409. A rewatch gets a new UUID. Answers are current values with a revision counter. Migration 0002 leaves prior manual titles unlinked. Migration 0003 preserves existing answers and adds profile versioning. No historical answer snapshots, watch-status editing, trained predictions, model calls or scheduled discovery yet.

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

**Upgrade the development schema to 0004** with `uv run alembic upgrade head` before using saved predictions or readiness. The migration creates an empty predictions table. Rolling it back drops those records. The preview endpoints require no database, catalogue or model credentials.

In [/docs](http://127.0.0.1:8000/docs), expand **Taste scoring**. Run `POST /shortlists/preview` with its example. The first candidate matches on pacing and partially matches on tension. Its fit is 0.8333 over two of five dimensions. Change the history's preferred pace to fast and candidate 302 moves up. IDs in preview and shortlist requests are caller-supplied. These local calculations never verify IDs or fetch movie features.

| Endpoint | Purpose |
|---|---|
| POST /shortlists/preview | Supply history, candidates and optionally seen IDs, exclude IDs and limit. No writes. |
| POST /shortlists | Supply candidates, exclude and limit. Use stored preferences and automatically remove linked viewings of any status. Manual title-only entries cannot be matched reliably. |
| PUT /predictions/{tmdb_id} | Freeze one first-watch estimate for a selected movie. Send the same features and audience as the shortlist entry, omitting tmdb_id from the body. Pass `?expected_version=` with the shortlist profile_version for a protected first write. |
| GET /predictions/{tmdb_id} | Inspect the historical fit, coverage, audience, versions and timestamp. Profile edits never rescore that record. |
| POST /evaluations/audience/preview | Retrospective comparison on up to 500 unique first-watch rating pairs. The built-in synthetic example has raw MAE 1 and calibrated MAE 0. |
| GET /evaluations/audience | Compare frozen audience ratings against later eligible first logs. Only labels recorded before each prediction can enter its calibration. |

Use **self-authored or otherwise permitted** whole-film features. Use a concrete choice from the dimension table above, optionally with reliability from 0 to 1 (default 1). Omit unknown levels. An optional permitted audience average is on the 1–10 scale. A personal fit in [0,1] measures compatibility. It has no interpretation as a rating or probability. The 50-candidate maximum applies before deduplication. Identical IDs with conflicting inputs return 422. Personal matches come first, ordered by fit, then coverage. Audience-only and unscored entries follow. Smaller IDs win ties. The result contains up to five entries.

For a real prediction, choose an unseen movie ID from search. The following prediction PUT body contains illustrative values.

~~~json
{"features":{"pacing":{"level":"slow","reliability":0.8}},"audience":7.4}
~~~

An unknown film requires TMDB verification. Only the film lookup goes to TMDB. Successful writes store the verified movie, feature inputs, optional audience rating and aggregate estimate. A matching retry returns the original even after viewing. Changed input, a previously logged movie without a forecast, a stale first write or an entirely unscorable request returns 409. For a meaningful outcome, log the same ID once after watching with status finished, rating and an accurate timezone-aware watched_at. Later rewatches cannot fill gaps in the first log.

The report skips missing outcomes and invalid chronology. Calibration fits a line per held-out film after three training examples with varying audience scores. Compare the two paired errors on the same films. An empty comparison returns null errors. A small or synthetic cohort demonstrates mechanics only. The personalized rating model, discovery agents and automatic ranking of a fetched catalogue remain future work.

## Backend delivery order

1. **Catalogue and check-ins** — verify a search, a detail lookup, a manual viewing, a linked viewing, a rewatch and contradictory feedback. Synthetic transport tests cover this flow. Live TMDB and Neon checks need local credentials.
2. **Evidence before inference** — the five-dimension profile now replays retained observations, protects versioned edits and keeps corrections separate from the viewing diary. Test the no-save preview or the PostgreSQL integration suite.
3. **Scoring and evaluation** — local fit, frozen first estimates and two audience baselines are available. The separate Ridge rating experiment remains scheduled for week 9.
4. **Agent workflows** — add the bounded gateway, three specialists, tracing, manual missions and scheduled triggers in the order specified by Slice 1. Keep the frontend deferred.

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
