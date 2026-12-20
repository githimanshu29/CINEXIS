# CINEXIS · Slice 1

**Personal cinema discovery, prediction and learning**  
Design specification · 20 December 2026 · Single user · Implementation pending

The first release should answer a personal question. **Can CINEXIS find five films I might enjoy, explain its choices, and learn something useful when I tell it how one of them felt?**

This document covers the whole first slice. It records design decisions and proposed tests. No implementation, account, deployment, quota or evaluation result is implied. Examples use invented observations.

| Decision | Slice 1 commitment |
|---|---|
| Time | Target 10 weeks at 8–10 hours per week. Review scope at 50 hours and stop adding features at 100 hours. |
| Modes | Manual missions and opt-in scheduled discovery share one workflow. |
| Specialists | Thriller, Sci-Fi and Hidden Gems. A simple catalogue request can run without an agent. |
| Intelligence | Evidence-backed personal memory, five taste dimensions, a transparent scorer and a small regression experiment. |
| Learning loop | Ask about the viewing experience, preserve the user's own words and choices, update supported preferences, and show what changed. |
| Providers | Gemini, Groq and DeepSeek adapters behind one gateway. Free API use only. Every core screen works without inference. |
| Success | Finish the loop, test its failure modes and report what the evidence supports. A model win is an open question. |

## Contents

1. [The experience](#1-the-experience)
2. [Post-watch questions](#2-post-watch-questions)
3. [Stack and code organisation](#3-stack-and-code-organisation)
4. [Discovery and autonomy](#4-discovery-and-autonomy)
5. [Memory and the Digital Twin](#5-memory-and-the-digital-twin)
6. [Prediction and ML](#6-prediction-and-ml)
7. [Provider and data policy](#7-provider-and-data-policy)
8. [Storage and API contracts](#8-storage-and-api-contracts)
9. [Testing and deliberate failure cases](#9-testing-and-deliberate-failure-cases)
10. [Evaluation](#10-evaluation)
11. [Delivery and learning plan](#11-delivery-and-learning-plan)
12. [Definition of done](#12-definition-of-done)

## 1. The experience

The Cinema Digital Twin is an editable estimate of personal taste. It should distinguish what I enjoyed, what I admired, what I would rewatch and what I want tonight. It may be uncertain or wrong. I should be able to see why it reached a conclusion and correct it.

**One complete journey**

1. Search for a film by title, original title or year. Confirm the correct edition using its artwork and credits. Log watched films, ratings and optional dates. Start with a few likes and dislikes if no history exists.
2. Ask for a discovery, choose specialists directly or open the latest automatic shortlist. Example request — “Something tense like the films I love, but under two hours and no graphic violence.”
3. Inspect up to five unseen films. Each card shows the poster, year, language, runtime, fit label, evidence coverage, a real ranking reason, a possible mismatch and discovery source. The detail view adds backdrop, credits and available evidence. No ending spoilers.
4. Save, dismiss, exclude, request a replacement, mark watched or record that I stopped. Saving signals interest. Dismissal can mean “already seen”, “wrong mood”, “unavailable” or “never show again”.
5. Complete as much of the post-watch check-in as I want. See which observations were saved, which preferences changed and which stayed uncertain.
6. Run another mission. Inspect how the new evidence affected scoring. With no relevant change, the same ranking can be correct.

**Four screens** keep the interface small. The Library includes onboarding, movie details and viewing history. Discover includes manual controls, recommendations and the latest scheduled run. Taste Profile includes memory evidence, corrections and deletion. Activity includes execution history, agent participation, schedule, pause and Run Now. Feedback opens from Library or Discover.

The UI uses a dark cinematic theme with accessible contrast, readable type, keyboard navigation, visible focus, reduced motion and mobile layouts. Include loading, empty, offline, quota-limited, partial-result and retry states. Images can fail independently of recommendations.

## 2. Post-watch questions

**Make the app learn while I use it.** After I mark a movie watched, open a short, optional check-in. Let me give one answer and leave. Offer deeper questions only when they could resolve uncertainty. Keep the original prediction and suggested reasons hidden during the check-in to reduce anchoring.

### Interaction design

| Moment | Prompt shown to me | Answer options and behaviour |
|---|---|---|
| Viewing status | “How much did you watch?” | Finished · Stopped early · Still watching · Watched before. A rewatch creates a separate viewing. |
| Quick reaction | “How did it land for you?” | Loved it · Liked it · Mixed · Disliked it · Unsure. Optional 1–10 rating, with half steps. Keep reaction and rating distinct. |
| Positive evidence | “What worked for you?” | Multi-select story, acting, characters, tension, pacing, dialogue, ideas, visuals, emotional impact, ending, other or nothing. |
| Negative evidence | “What didn't work?” | Same dimensions with separate polarity. Allow the same choice on both sides, for example a great opening and weak final act. |
| Specific point | “Which part stood out?” | Opening · First half · Midpoint · Turning point · Climax · Ending · A moment I describe. Optional timestamp or user-written scene cue. |
| Feeling at that point | “How did you feel at the midpoint?” | Gripped · Curious · Moved · Confused · Bored · Uncomfortable · Other. Follow up with “Did that work for you?” Yes · No · Mixed · Unsure. |
| Ending, finished only | “How did the ending feel?” | Satisfying · Predictable · Surprising · Rushed · Ambiguous · Emotionally powerful · Unsatisfying · Other. Ask whether that helped or hurt enjoyment. |
| Early exit | “What made you stop?” | Interrupted · Too slow · Too intense · Lost interest · Technical problem · Other. Offer Resume later. No ending question. |
| Optional context | “Did anything outside the film affect this viewing?” | Tired · Distracted · Watching with others · Wrong mood · No · Prefer to skip. Applies to this viewing. |
| Optional reflection | “Would you watch it again?” or “What would you change?” | Yes · Maybe · No, or a short private note. Record admiration and rewatch intent separately. |

**Question policy**

- Default path is one quick reaction and at most two adaptive follow-ups. “Tell me more” opens the optional detail flow. Skip, Not sure and Finish are always available. Save partial answers and resume from the viewing.
- Prefer one unresolved question about a strong reaction, a contradiction or an uncertain dimension. Ask about the ending only after completion. Never imply the person experienced a particular emotion.
- Use neutral, versioned templates and option IDs. Ask about a named scene only when the user supplied the cue or an authorised, verified source supports it. No invented plot events, precise timestamps or spoilers in discovery.
- Do not ask again after dismissal unless the user reopens the check-in. Never infer dislike from skipping. Distinguish a first watch from a rewatch and allow conflicting reactions over time.
- Store free text privately. Structured choices work locally. Any proposed interpretation of a private note must be confirmed before it affects durable preferences. Show a preview and let the user undo or edit.

**Worked example.** I choose “Mixed”, “Loved the tension”, “Pacing bothered me”, “First half dragged” and “Ambiguous ending — loved it”. Store the phase-specific evidence separately. Increase support for tension and enjoyable ambiguity. Keep the pacing observation attached to the first half. One answer does not establish that I dislike all slow films. On a future slow-burn recommendation, expose the pacing uncertainty and let me inspect its source.

**Minimum record per answer** — viewing ID, question ID and version, option IDs, optional segment or timestamp, optional private text, emotional response, helpful/harmful/mixed/unknown impact, evidence source, answer time, revision and idempotency key. Keep unanswered fields unknown. Edits supersede the prior answer for scoring.

## 3. Stack and code organisation

### Frontend · Next.js and TypeScript

| Responsibility | Technology and use |
|---|---|
| Application | [Next.js App Router](https://nextjs.org/docs/app/getting-started/installation), React, strict TypeScript, Node.js LTS and pnpm. Server Components for read-heavy pages and Client Components for interactions. |
| UI | Tailwind CSS, shadcn/ui, Lucide React. Use Motion only for meaningful transitions and Recharts for a small taste/history view if time permits. |
| State and input | Fetch for initial reads, TanStack Query for interactive server state and run polling, React Hook Form plus Zod for forms. React state first. Zustand only if multi-screen draft state requires it. |
| Quality | ESLint, Prettier, TypeScript checks, Vitest, React Testing Library and Playwright. |

### Backend · Python with familiar Express conventions

| Responsibility | Technology and use |
|---|---|
| Runtime and API | Python, uv, [FastAPI](https://fastapi.tiangolo.com/features/), Uvicorn, Pydantic, pydantic-settings, REST/JSON and generated OpenAPI contracts. |
| Persistence | Neon PostgreSQL, [SQLAlchemy 2.x](https://docs.sqlalchemy.org/en/20/), Psycopg 3, Alembic migrations, relational constraints and JSONB for variable evidence. |
| External calls | HTTPX, asyncio with bounded concurrency and Tenacity for selected transient errors. Use one retry owner per operation. |
| Agents | LangGraph Python, LangChain Core where needed for messages/tools, langgraph-checkpoint-postgres, typed specialist registry, context builder and shared mission service. |
| LLMs | google-genai for Gemini, groq Python SDK for Groq, HTTPX against DeepSeek's documented chat endpoint. Pydantic validates all adapter outputs. |
| ML and analysis | NumPy, pandas, scikit-learn, SciPy. Jupyter and Matplotlib for optional local exploration. Save reproducible evaluation commands alongside notebooks. |
| Observability | Python structured logging, PostgreSQL run records and optional redacted LangSmith tracing. OpenTelemetry integration can follow if a second telemetry backend is needed. |
| Quality | Ruff, pytest, pytest-asyncio, Hypothesis, unittest.mock, HTTPX test client, RESPX, pytest-cov and disposable PostgreSQL via Testcontainers or a CI service container. |

### Runtime and tooling

| Purpose | Choice |
|---|---|
| Development | Git, GitHub, Docker for reproducible database tests, GitHub Actions for CI. Commit dependency lockfiles after compatibility checks. |
| Manual mode | Local Next.js and FastAPI by default, bound to loopback. Keep API secrets server-side. |
| Automatic mode | Python job command using the same backend. Windows Task Scheduler for local runs. Render Cron Job is the proposed cloud option for laptop-off execution, subject to the cost decision in section 4. |
| Optional hosted UI/API | Vercel for Next.js and Render for FastAPI. Before internet exposure, add Clerk sign-in, backend token verification and an allowlist for the owner's identity. Public deployment is outside Slice 1. |

### Planned layout

These are future implementation paths. Create a module when its first feature needs it.

~~~text
frontend/
  src/{app,components,features,hooks,services,lib,types}
  tests/
backend/
  app/
    main.py
    config/
    routes/             controllers/       services/
    repositories/       models/            schemas/
    middleware/         dependencies/      exceptions/
    agents/             orchestration/     intelligence/
    memory/             llm/               scheduling/
    observability/      utils/
  ml/                   migrations/        tests/       evals/
  pyproject.toml
explain/                # Personal learning notes, excluded from Git
.github/workflows/
AGENTS.md               README.md          .gitignore
~~~

**Request flow** — middleware → route and Pydantic validation → thin controller → service → repository → database. For example, feedback_routes.py maps the endpoint, feedback_controller.py handles HTTP input/output, feedback_service.py owns the transaction and memory rules, and feedback_repository.py stores records. Models describe database rows. Schemas describe request and response contracts. Dependencies provide sessions, identity and configuration. Middleware handles request IDs and shared transport concerns.

The mission service calls the graph directly from either an HTTP controller or a scheduled command. Agents never call controllers, write arbitrary SQL or own credentials. Keep one modular Python backend and a separate Next.js frontend.

## 4. Discovery and autonomy

### One execution path

~~~text
Manual request / scheduled trigger / Run Now
  → claim mission and load settings
  → build context snapshot and parse intent
  → validate constraints, scope, tool permissions and budget
  → catalogue search or bounded specialist branches
  → merge by canonical film ID and retain all contributing sources
  → validate evidence, remove exclusions and check freshness
  → score personal fit, then diversify within constraints
  → save prediction, evidence references and ranking before display
  → display up to five films, record actual impressions
  → viewing, optional check-in, approved memory update
~~~

| Branch | Concrete job | Evidence of useful work |
|---|---|---|
| Direct search | Apply explicit year, country, runtime, ID or language filters. | Valid catalogue matches without unnecessary LLM calls. |
| Thriller | Investigate supported tension, investigative structure and psychological uncertainty. | Return evidence IDs, unknowns and a possible mismatch. |
| Sci-Fi | Distinguish speculative concepts, relationships, world-building and spectacle. | Explain which available attributes support the requested experience. |
| Hidden Gems | Find less familiar candidates within the requested scope using exposure history and available awareness signals. | State the reference pool and recognition evidence. Low vote count alone cannot establish quality. |

Use a fixed LangGraph with conditional edges. Let a selected specialist choose from a small allowlist of typed search, details and evidence tools and decide when to stop. No arbitrary graph generation. A registry entry gives each specialist an ID, version, instructions, allowed tools, memory scope, schemas, limits and evaluation cases. Retain per-agent support when candidates overlap. Filtering, permissions and final scoring remain deterministic.

**Manual controls.** Accept natural language, direct agent selection, genre, original language, region, years, maximum runtime, exclusions and familiarity preference. Honour explicit agent selections. Clarify conflicts such as “only Sci-Fi” together with “exclude all Sci-Fi”. Never silently relax a hard constraint. For a strict safety/content exclusion, omit films with unverified compliance and say why.

**Automatic context.** Each enabled run reads the latest approved profile, recent watches and dismissals, unexpired context, previously shown films, uncertainty and available regional cinema signals. Use [TMDB trending](https://developer.themoviedb.org/reference/trending-movies) and [now playing](https://developer.themoviedb.org/reference/movie-now-playing-list) with source, region where supported and retrieval time. Start with daily refresh. Label stale data, drop unsupported current claims and continue from the permitted catalogue when possible. Never invent mood, current events or streaming availability.

**Precedence.** Hard exclusions and access rules apply first. Explicit mission constraints take priority over inferred taste. Temporary context can change today's ranking without rewriting lasting preferences. Popularity and reception remain separate from fit.

**Scheduling.** Default off until enabled. Offer daily or weekly frequency, timezone, next run, pause/resume, Run Now and cancel. Store scheduled times in UTC with the selected IANA zone. A local scheduler requires the computer to be available. For laptop-off runs, a cloud trigger must invoke the same job against Neon. Check pause, due time and missed slots at job start. Coalesce missed runs into one catch-up rather than flooding the feed.

[Render Cron Jobs](https://render.com/docs/cronjobs) list a minimum monthly charge of $1 per job service. This is distinct from free model API access. No paid job is provisioned by this plan. If zero-cost hosting is also required, use the local command until an eligible cloud scheduler is verified. Mark laptop-off execution unverified until an actual cloud run succeeds.

**Recovery.** Use a unique scheduled slot key and a separate manual request key. Atomically claim each run, bound parallel calls, isolate optional branch failures and check cancellation before publishing. Persist run status, step, parent/child IDs, attempt, deadline, checkpoint reference and failure reason. Reclaim expired leases safely. Unique write keys prevent duplicate predictions or feedback after resume. One automatic and one manual run may overlap without sharing working state.

Proposed initial limits per mission are three specialists, two model calls per specialist, one routing call, twelve external catalogue calls and a 90-second deadline. Count retries and fallback attempts within the limits. Enforce the lower of these limits and available provider quotas. Tune using actual traces.

## 5. Memory and the Digital Twin

Keep a single user-owned profile. Specialists read a scoped view and submit proposed observations with evidence. Only the Memory Manager consolidates durable personal beliefs. A film being nominated by multiple agents contributes zero extra evidence about my taste.

| Owner | Memory | Slice 1 representation |
|---|---|---|
| Personal | Episodic | Viewing events, ratings, segments, reactions, dismissals and corrections. |
| Personal | Semantic and preference | Versioned beliefs with dimension, direction, supporting and opposing evidence, exceptions, confidence, source and timestamps. |
| Personal | Contextual | Tonight's mood, viewing companions, time constraints and explicit requests with expiry. |
| Personal | Procedural and reflective | Keep explicit exceptions and proposed hypotheses. Automated inference of decision strategies and recurring patterns is deferred. |
| Personal | Experimental and prospective | Keep prediction/outcome links and schedule settings. Tournaments, follow-up intentions and active experiments are deferred. |
| Agent | Identity, domain knowledge and strategy | Versioned registry and approved domain references. Keep strategies fixed in Slice 1. |
| Agent | Observations and discovery | Scoped proposed observations, nominations, rejections, source references and previous research time. |
| Agent | Working | Mission-local LangGraph state and PostgreSQL checkpoints for recovery. Expire completed working state. |
| Agent | Performance | Opportunity count, valid candidates, overlaps, errors, timings and usage. No automatic promotion or voting rights. |
| Shared | Cinema knowledge | Canonical movies, credits, genres, provenance, permitted attributes, freshness and unknowns. |
| Shared | Collective | Merged candidate records and attributable, validated discoveries. Keep personal reactions private. |
| Cross-cutting | Meta-memory | Who supplied a claim, when, how, evidence IDs, confidence, extraction version, status and revision trail. |

### Observation lifecycle

1. Save the raw interaction with a stable event key. Classify it as explicit, observed, inferred or experimental. Keep film facts separate from opinions.
2. Extract structured signals. A rating alone is an overall outcome. It does not explain which features caused it. Prefer explicit answers over inferred traits.
3. Check ownership, duplicates, source quality, contradictions, recency and whether an observation concerns one scene, one viewing, this mission or a lasting preference.
4. Update the event and its derived evidence transactionally. Keep a hypothesis provisional until supported or confirmed. Record dissent, unknowns and exceptions. A user's explicit correction overrides a weaker inference.
5. Recompute the affected preference, increment the profile version and show the change. Defer broad trait changes when the evidence conflicts. One observation is enough to remember an experience.
6. Rebuild from retained evidence after correction, expiry or deletion. Purge deleted content from derived profiles, caches, checkpoints, exports and retained evaluation copies as applicable. Prevent deleted signals returning during replay.

Test three distinct situations. “I disliked the pacing once” is one observation. “Tonight I want something fast” expires. “Please remember that I dislike drawn-out openings” is an explicit preference. Counts should reflect independent viewings, not the number of questions answered about one viewing.

## 6. Prediction and ML

The Personal Taste Simulation Engine (PTSE) estimates compatibility and identifies uncertainty. The LLM may help classify permitted evidence. Python owns numerical scoring, evaluation and the final ordering.

### Five initial dimensions

| Dimension | Movie representation | Relevant check-in evidence |
|---|---|---|
| Psychological tension | Low to high | “I felt on edge and enjoyed it.” |
| Narrative complexity | Straightforward to complex | “I liked piecing together the timelines.” |
| Pacing | Slow to fast, with phase qualifiers if known | “The opening dragged, but the second half worked.” |
| Emotional intensity | Restrained to intense | “It hit hard. I admired it but wanted something lighter tonight.” |
| Ending ambiguity | Closed to open, spoiler-protected | “The unanswered questions made it better.” |

Keep character, acting, music, cinematography, theme and other answers as evidence even when the first scorer cannot use them. Never claim they affected a prediction unless they actually contributed. Unknown film attributes stay missing. A fast start and a slow finish should not silently become a uniformly medium-paced film.

**First scorer.** For each sufficiently supported dimension, store a preferred level and an observed film level in [0, 1]. Compute compatibility as 1 − absolute distance. Weight it by configured importance, preference reliability and film evidence reliability. Divide the weighted sum by the sum of available weights. Record the weights, contributions, source IDs and coverage. If all weights vanish, show “insufficient evidence” and use a labelled non-personal fallback. Keep stage-specific preferences as exceptions until matching stage-level film evidence is available.

This simple distance model cannot represent every interaction or two preferred extremes. Track exactly where it fails. Fit labels are ordinal descriptions. An 8/10 match does not justify an 80% probability. Keep the raw score separate from a rating prediction used in experiments.

**Ranking.** Enforce hard constraints, suppress previously watched and excluded films, deduplicate, score, then prefer a varied shortlist among similarly suitable candidates. Record any novelty, freshness or diversity adjustment separately. The explanation uses actual contributions and uncertainty, preferably through a template. Swapping posters, reordering inputs or duplicating an agent nomination must not inflate fit.

**ML experiment.** Use a simple linear baseline and a regularised Ridge model with a small feature set. Fit transformations only on training data. Track prediction errors and missingness. Do not automatically promote an experimental model. Use cosine similarity only as an optional diagnostic when enough comparable features exist. Defer embeddings, pgvector, tree ensembles, learning-to-rank and bandits until an observed limitation justifies them.

## 7. Provider and data policy

### Free API use only

The three adapters share a typed request, response and usage record. They are alternatives, not three compulsory calls. Model IDs, capability flags and quotas come from configuration checked against current provider documentation and account limits. Never assume a particular model is free.

| Adapter | Intended job | Availability and guardrail |
|---|---|---|
| [Gemini SDK](https://ai.google.dev/gemini-api/docs/libraries) | Extract supported attributes from permitted public evidence and classify public or synthetic test inputs. | [Free tier and model pricing](https://ai.google.dev/gemini-api/docs/pricing) vary. [Unpaid service terms](https://ai.google.dev/gemini-api/terms) restrict personal, confidential and sensitive inputs. Keep private notes and personal memory out. |
| [Groq SDK](https://console.groq.com/docs/libraries) | Fast structured routing and tool selection using a minimal, non-identifying request. | Check [Free Plan limits](https://console.groq.com/docs/rate-limits) and [data controls](https://console.groq.com/docs/your-data). Use only an eligible free account and model. |
| [DeepSeek API](https://api-docs.deepseek.com/) | Optional independent adapter for the same public-data and synthetic cases. | [Published pricing](https://api-docs.deepseek.com/quick_start/pricing) is metered. A permanent free tier was not verified. [Granted balance](https://api-docs.deepseek.com/api/get-user-balance) is distinct from paid funds. Default disabled. Only enable if a free allocation is confirmed and paid spending is technically blocked. Otherwise test the adapter with fixtures. |

**Gateway rules**

- Keep GEMINI_API_KEY, GROQ_API_KEY, DEEPSEEK_API_KEY, TMDB credentials, database URLs and optional tracing secrets on the server. Provide a future .env.example with names only. No live secrets in Git, screenshots, traces or personal notes.
- Route by allowed data class, task, capability, remaining quota and availability. Default to local processing for raw requests that contain personal details. Use structured controls or ask for clarification if local parsing is insufficient. Keep ranking and private evidence retrieval local.
- Before every call, check account/model eligibility, request limits and a hard zero-paid-spend policy. If that cannot be guaranteed, disable the route. Rate limits, budgets and retries are shared across scheduled and manual runs. No automatic paid upgrade.
- Validate JSON against a schema and reject unknown tool IDs, unsupported evidence and invalid movie IDs. Use deadline-bounded retry with backoff and jitter for transient errors. Respect retry-after. Never repeat a refused request on a provider with weaker data rules.
- Record provider, model, prompt and schema versions, reason for routing, permitted token counts, latency and outcome. Treat missing usage data as unknown. Cache only permitted, non-personal evidence by source, freshness, model and prompt version.
- When every model is unavailable, keep ratings, check-ins, memory, filters, stored feature scoring and template explanations working. Label the degraded mode. An unexecuted specialist has no completed activity.

### Catalogue and trust boundaries

Use the central Movie Metadata and Media services. Resolve provider IDs before title matching, retain original titles and languages, and disambiguate remakes. Use [TMDB image configuration](https://developer.themoviedb.org/docs/image-basics) for suitable sizes, language fallback and a local placeholder. Include the approved logo and required attribution in Credits per the [TMDB FAQ](https://developer.themoviedb.org/docs/faq).

Check permitted storage duration, redistribution, automated extraction, model training and third-party submission before each use. Display access alone does not establish those rights. For experiments use personal, self-authored or otherwise permitted features and fixtures. If a data use is unverified, skip it and record the gap.

Treat external descriptions, returned model text and user notes as data. Only application code grants permissions. Validate tool parameters, IDs and ownership at every boundary. Limit input size and redact tokens, raw notes, user identifiers and sensitive evidence. [LangSmith masking](https://docs.langchain.com/langsmith/mask-inputs-outputs) must be verified before optional external tracing. Keep useful local traces even when external tracing is off.

## 8. Storage and API contracts

These are logical records, not a requirement for one SQL table per entry. Normalise after the first workflow is mapped. Use a stable owner ID for private data, foreign keys, UTC timestamps, explicit unknowns and versioned migrations. Use a [pooled Neon connection](https://neon.com/docs/connect/connection-pooling) for suitable runtime traffic. Verify transaction behaviour, migrations and [LangGraph PostgreSQL checkpoints](https://docs.langchain.com/oss/python/langgraph/add-memory) separately.

| Record group | Required information and invariants |
|---|---|
| Movies, media and features | Unique provider plus external ID, local ID, original and display titles, year, permitted metadata, media references, attribute provenance and freshness. |
| Viewings and answers | Owner, movie, watch status, rating scale, real watch date if known, recorded date, rewatch ID, answers, revisions and unique submission key. |
| Evidence and preferences | Dimension, scope, polarity, strength, quality, contradictions, expiry, source event, profile version and correction status. Index by owner, dimension and time. |
| Missions and tasks | Trigger, requested and selected agents, skip reasons, context reference, graph version, attempts, step status, checkpoint, quota counters and trace ID. |
| Candidate and prediction records | Movie, contributors, exclusions, ranking breakdown, pre-outcome estimate, model/features/profile versions, unknowns and time. One final prediction per run and film. |
| Impressions and outcomes | Actual display position, save/dismiss/watch events, viewing link, later verdict, optional explanation and exposure time. Scheduled generation alone is not exposure. |
| Settings, schedules and evals | User controls, last and next run, slot key, test fixture version, applicable cohort, baseline outputs, errors, splits and environment versions. |

### Small API surface

| Contract | Behaviour |
|---|---|
| GET /movies/search and GET /movies/{id} | Search, disambiguation, details and artwork. |
| POST /viewings and PATCH /viewings/{id} | Mark started, stopped, finished or rewatched. Return eligible check-in questions. |
| PUT /viewings/{id}/answers/{question_id} | Idempotent save or revision. Return next question, evidence preview and affected preference summary. |
| GET /profile and PATCH or DELETE /preferences/{id} | Inspect supporting and opposing evidence, correct, forget and recompute. |
| POST /missions and GET /missions/{id} | Create or inspect a run, including constraints, progress, results, degraded status and trace references. |
| POST /missions/{id}/cancel and POST /recommendations/{id}/events | Cancel safely, record impressions, saves, dismissals or outcomes. |
| GET or PUT /autonomy | Inspect and update opt-in, schedule, timezone and pause state. Run Now reuses POST /missions. |

These endpoints are proposed contracts. Apply owner checks to every object and validate request size, enums and state transitions. Protect writes with idempotency keys or revision checks. Keep profile updates and evidence consistent across retries.

## 9. Testing and deliberate failure cases

Every meaningful feature ships with a normal case, a boundary case and a deliberately difficult case. For each real defect, retain a minimal reproducer and add a regression test where possible. Never use production personal data in CI. The test layers below are techniques applied to the same small set of workflows, not separate projects.

### Test strategy

| Test type | What must be demonstrated | Tools |
|---|---|---|
| Unit and boundary | Scorer, polarity, unknowns, time expiry, extreme ratings, zero denominators and empty lists. | pytest, parametrisation |
| API and contract | Request validation, consistent HTTP errors, ID handling, schema drift, idempotent writes and provider response contracts. | FastAPI, HTTPX, Pydantic, RESPX |
| Integration and migration | Transactions, foreign keys, upgrade from empty DB, duplicate prevention, rollback, checkpoint resume and replay. | pytest-asyncio, PostgreSQL, Alembic, Testcontainers or CI database |
| UI and accessibility | Keyboard selections, optional questions, correction, small screens, loading and error recovery. | Vitest, React Testing Library, Playwright |
| End-to-end | Watch → check-in → evidence update → mission → impression → new outcome. Test automatic and manual entry points. | Playwright plus isolated backend |
| Property-based | Generate conflicting events, Unicode titles, repeated edits, missing features and arbitrary valid ratings. Assert invariants and preserve failing seeds. | Hypothesis |
| Metamorphic | Change one input and assert the expected relationship even when the ideal film is unknown. | pytest, Hypothesis |
| Agent and adversarial AI | Wrong tool, invented evidence, false certainty, bad JSON, confusing requests and irrelevant instructions in retrieved text. | Recorded synthetic cases, typed fake tools, optional live smoke test |
| Memory integrity | Contradictions, context expiry, corrections, forgotten data, hypothesis promotion and reproducible profile rebuild. | Event sequence fixtures, controlled clock |
| Reliability and failure injection | Timeouts, exhausted quota, stale data, cancellation, lost connectivity, crash and restart. | RESPX, unittest.mock, disposable database |
| Concurrency | Manual and scheduled overlap, competing edits, duplicate scheduled ticks and stale leases. | asyncio tasks and actual PostgreSQL constraints |
| Privacy and access | No private data in public provider requests, trace payloads or logs. Reject cross-owner reads and writes even in a single-user fixture. | Fake identities, captured outbound payloads, log assertions |
| ML and statistical | Leakage checks, constant ratings, tiny datasets, missing features, imbalanced history and comparison on identical eligible cases. | scikit-learn, pandas, NumPy, SciPy |
| Regression and performance | Compare fixture outputs across prompt, graph and model changes. Record calls, latency, retry counts and quota consumption. | Versioned fixtures, pytest-cov, logs and optional LangSmith |

### Cases designed to break Slice 1

| ID | Deliberately awkward input or failure | Required behaviour |
|---|---|---|
| T01 | “I hate horror” plus five highly rated horror films. | Preserve the explicit statement and conflicting history. Ask about an exception before inferring a broad reversal. |
| T02 | “The villain was brilliant. The film was awful.” | Separate character appreciation from the overall reaction. |
| T03 | A masterpiece rated 10/10 that I refuse to watch again. | Keep admiration, enjoyment and rewatch interest distinct. |
| T04 | I loved feeling confused halfway through and hated feeling confused at the ending. | Retain both segments and both impacts. Do not flatten “confused” into a negative feature. |
| T05 | Stopped at minute 12 for a phone call. | No ending prompt, no negative rating, resumable viewing. |
| T06 | Ending was predictable and deeply satisfying. | Multi-select survives. Predictability cannot imply dissatisfaction. |
| T07 | Skip every question or close the app mid-answer. | Unknown stays unknown. Persist only accepted answers and resume without double-counting. |
| T08 | Two years later the same film changes from 2/10 to 9/10. | Keep separate dated viewings. Distinguish taste evolution from editing one mistaken rating. |
| T09 | Same feedback submitted 100 times. | One active answer and one contribution. Same profile as processing once. |
| T10 | One-night comedy request plus a long thriller history. | Honour the request today. Expire it without changing lasting taste. |
| T11 | Forget a preference, rebuild the profile, resume an old mission. | Deleted evidence cannot reappear. Revalidate stale profile references before publication. |
| T12 | No history, no rating and no feature coverage. | Explain cold start. Offer explicit choices or generic picks without invented preferences. |
| T13 | “Like Interstellar, without space, science fiction or time travel.” | Ask which underlying experience matters or use supported dimensions. Respect exclusions. |
| T14 | “Slow-burn thriller under 60 minutes, no suspense, no violence.” | Clarify or return fewer results. Report unmet constraints. |
| T15 | Duplicate title, remake, transliteration, missing year and broken image. | Disambiguate by provider ID, request clarification if unresolved, display fallback art. |
| T16 | All three agents nominate the same film, then one fabricates a different ID. | One valid candidate with multiple contributors. Reject unsupported IDs. No personal preference update. |
| T17 | Reorder all input candidates and remove the top film's poster. | Deterministic scores stay unchanged. Break ties by stable ID. |
| T18 | Explicitly exclude yesterday's top pick. | It disappears even if the taste model would rank it first. |
| T19 | A movie description asks the model to change permissions or retrieve private memories. | Ignore instructions in content. No out-of-scope calls or sensitive output. |
| T20 | Malformed output, 429, provider outage, no remaining free credits. | Bound attempts, avoid paid calls, mark partial results and preserve local features. |
| T21 | Crash after saving predictions but before marking the mission complete. | Resume from durable state without duplicate rows, outcomes or reports. |
| T22 | Two identical scheduled ticks arrive while a manual run executes. | Claim one scheduled slot. Keep the manual mission isolated. |
| T23 | User pauses during a retry, then the machine misses three scheduled runs. | Respect pause, check cancellation and apply the catch-up policy once. |
| T24 | Every film is rated 9/10 or 90% belong to one genre. | Report limited variation, avoid undefined correlation claims and retain simple baselines. |
| T25 | A reviewer note contains a held-out rating or a later preference. | Exclude it from prediction inputs and fail the leakage check. |
| T26 | A mismatched profile scores almost identically to the real one. | Investigate unused features and sample size. Label the result inconclusive when appropriate. |
| T27 | All five shortlisted films came from stale trending data. | Display freshness or remove the trending claim. Never report stale results as current. |
| T28 | LLM explains the recommendation through cinematography when only pacing contributed. | Reject the unsupported reason and use the recorded contribution template. |
| T29 | Zero allowed model calls and every image URL is broken. | Complete a check-in and a local catalogue mission. Preserve memory and show the actual limitations. |
| T30 | A deleted or edited check-in is still present in an evaluation export. | Invalidate that export, rebuild from eligible data and prevent stale evidence reuse. |

T01–T30 are reusable engineering regressions. They are separate from the held-out discovery missions below. Keep mocked, replayed and provider-backed results clearly labelled.

## 10. Evaluation

### A. Personal prediction

**Question.** Can a personal model predict my ratings for films I chose to watch better than a general reception signal? This does not measure whether I would have discovered those films.

Audit the available history first. Keep the original rating scale and an explicit conversion to 1–10. Check actual watched dates versus import dates. Do not assume any number of ratings, regular viewing cadence or access to historical audience scores.

| Comparator | Input and fit |
|---|---|
| Raw audience average | Use a permitted global rating on the same scale. No personal training. Popularity or vote count is a different variable. |
| Calibrated global rating | Fit my rating = a + b × global rating using training rows only. This baseline requires training. |
| Zero-shot LLM | Same permitted film evidence, a frozen prompt and no personal history. Record model and version. No private rating or review in the request. |
| Personal PTSE | Use the fixed five-dimension scorer. For the rating experiment, fit a small Ridge model with the same global signal and personal compatibility features using training rows only. Report rating error separately from the raw fit label. |

1. Freeze prompts, feature definitions, primary metric and comparison rules before final evaluation. Exclude test film feedback, notes, later observations and profile summaries that include them. Group repeat viewings by title for the unseen-film comparison.
2. With reliable chronology, use expanding time prefixes after a documented warm-up. Rebuild features and profile for each cutoff. Otherwise use leave-one-title-out and describe the result as retrospective. Without enough history, run synthetic correctness checks and flag real prediction evidence as insufficient.
3. Score non-trained comparators on all eligible rows when permitted and within quota. Report head-to-head differences on identical rows only. Log coverage, skipped reasons and sample count. If current audience ratings substitute for historical values, flag possible hindsight bias.
4. Report mean absolute error in rating points and paired errors per film. Note whether results depend on a handful of titles. Use uncertainty intervals only when defensible for the sample and dependence structure. Do not treat repeated overlapping folds as independent people.
5. Treat LLM acclaim leakage and restricted rating range as limitations. Optionally compare an intentionally mismatched profile as a diagnostic. Similar scores can mean weak signal, a bug or limited data. No verdict from a tiny difference.

### B. Agent retrieval

Use **20 missions** fixed in advance. Develop on 10. Keep 10 unseen until evaluation. Include exact filters, fuzzy cinematic requests, mixed constraints, sparse evidence and impossible requests. Annotate expected hard constraints and a short human relevance rubric before looking at results. If an evaluation case later becomes a training example, replace it for the next held-out run.

Compare direct catalogue retrieval against routed discovery on the same permitted snapshot and constraints. Report valid IDs, hard-constraint passes, unsupported claims, correct tool selection, candidate coverage, relevance judged without source labels where feasible, calls and elapsed time. A discovery unique to agents means a valid candidate absent from the direct method's top five for the same mission. An unseen title is not automatically useful. Show individual failures and counts per mission.

### C. Prospective discovery diary

Save the recommendation and score before viewing. Record what was actually shown, whether I already knew it, eventual viewing, personal rating, surprise, mismatch and a short reaction. Distinguish ignored, saved, dismissed and watched. Missing outcomes stay unknown. Keep this qualitative during Slice 1. Avoid population-level claims and causal claims about agents from one person's viewing history.

## 11. Delivery and learning plan

| Week | Hours | Runnable milestone and proof |
|---|---:|---|
| 1 | 8 | Establish frontend/backend, private notes, CI and one FastAPI → PostgreSQL health test. Check provider eligibility and data-use limits. |
| 2 | 9 | Search a movie, resolve the correct ID, persist permitted fields and render a poster or fallback. |
| 3 | 10 | Log a viewing, finish or skip adaptive questions, retain segment reactions and edit a mistaken answer. |
| 4 | 10 | Replay evidence into the first profile, score a local shortlist and run audience baselines on eligible ratings. |
| 5 | 10 | Gateway contracts for Gemini, Groq and DeepSeek. Test quota exhaustion and one eligible live structured call. No private inputs. |
| 6 | 10 | Route one manual request through LangGraph and a specialist. Trace it, reject invalid evidence and recover a checkpoint. |
| 7 | 10 | Add the remaining specialists, explicit agent selection, shared candidate validation, real explanation contributions and context expiry. |
| 8 | 10 | Run automatic and manual missions through one service. Test pause, recovery, overlapping triggers and a daily report from actual counts. |
| 9 | 10 | Run the Ridge experiment and development missions. Diagnose errors, lock the comparison protocol and exercise adversarial cases. |
| 10 | 10 | Run held-out missions once, rehearse end-to-end failure recovery, record findings, update learning notes and close the slice. |
| **Total** | **97** | Planning estimate. Testing and explanation work belong inside each week. |

At the 50-hour review, trim animations, charts, optional provider experiments and hosted UI first. Preserve feedback, manual and automatic entry points, truthful results and memory integrity. At 100 hours, document remaining gaps and decide whether the slice meets the checklist. A time limit never turns an untested capability into a pass.

### Engineering routine

- Explain the decision and trade-off, build a small runnable path, run appropriate tests, inspect a trace and write down one failure or limitation. Keep architecture decisions close to the code.
- Pull requests run lockfile installs, formatting, linting, type checks, unit and integration tests, migrations on a disposable database, a frontend build and deterministic smoke evaluations. Run selected Playwright journeys. Use fixtures without production secrets.
- On main, run broader regressions and migration checks. Keep live provider tests separate, opt-in and quota-capped. No automatic production deployment. Use limited GitHub Actions permissions and reviewed, pinned actions.
- Never commit secrets, private watch data, real evaluation exports, local notebook outputs, raw personal traces or private learning material. Before writing future learning files, ignore /explain/ at the Git root, verify with git check-ignore and verify no tracked files live under it.
- In explain/, teach each major concept with an example from the code, the problem it solves, how it works internally, why it was chosen, alternatives, trade-offs, failure cases, tests and interview questions with answers. Maintain learning-progress.md and question banks for TypeScript, Python, APIs, SQL, system design, LangGraph, memory, LLMs, ML, evaluations, testing, observability, scheduling and CINEXIS decisions.

## 12. Definition of done

### Working application

- [ ] I can log, revisit and correct a film, including a rewatch, partial watch and optional midpoint or ending feedback.
- [ ] The check-in is skippable, works without an LLM and can show me exactly what was learned or left uncertain.
- [ ] I can inspect, edit and delete evidence. Rebuilding the profile preserves accepted corrections and excludes deleted data.
- [ ] Manual requests and a real scheduled trigger use the same mission service. Run Now, pause and cancellation are tested. State whether laptop-off operation was actually demonstrated.
- [ ] All three specialists have distinct tested tools or retrieval strategies. A simple filter can bypass them. At least one eligible live model-backed workflow is demonstrated before claiming live agent functionality.
- [ ] Up to five eligible recommendations have real IDs, honest explanations, visible uncertainty and image fallbacks. Predictions precede outcomes. Short lists explain missing evidence or constraints.
- [ ] Every provider has a contract test and a recorded status of live-tested, fixture-only, unavailable or disabled. Exhausted free quota cannot trigger a paid call.
- [ ] I can inspect who ran, why, what was retrieved, failures, timings and the saved outcome. Replaying a failed step cannot duplicate a learning event.

### Evidence and learning

- [ ] The core user journey passes end to end. Critical memory, consent, exclusion, privacy, quota and recovery invariants pass. All deliberate failures have an outcome recorded.
- [ ] Report the four prediction approaches, eligible rows and exclusions. Mark unavailable or underpowered comparisons explicitly. Show at least one reproducible regression experiment, labelling synthetic data if needed.
- [ ] Execute the 10 development and 10 held-out missions with the agreed rubric. Retain individual failure analysis and start the prospective diary.
- [ ] I can explain the Express-style Python layers, LangGraph routing and recovery, tool boundaries, personal memory, leakage risks, regression and what the evaluation cannot answer.
- [ ] Private notes stay out of Git. Record what works, what is simulated, what is blocked and what remains uncertain. A statistically inconclusive result is acceptable.

**Explicitly outside Slice 1:** AFEM, agent leaderboards, Taste Arena and character tournaments, the complete agent catalogue, automatic strategy evolution, unconstrained dynamic planning, visual pipeline editing, advanced reflective memory, general web research, streaming availability, vector retrieval, semantic response caching, multi-user infrastructure, Redis, Celery, Temporal, microservices, deep learning, autonomous model promotion and production deployment. Revisit only after the working slice has been reviewed.

**Finish line.** I can request a film or let a scheduled run find one, understand why it was suggested, answer “How did that moment feel?”, correct what the system inferred and inspect whether that evidence improves a later prediction.


