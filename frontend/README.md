# CINEXIS web

Run the local FastAPI application in one PowerShell terminal from the repository root.

```powershell
Set-Location backend
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In another terminal use Node 24 and pnpm 10.34.10.

```powershell
Set-Location frontend
pnpm install --frozen-lockfile
pnpm dev
```

Open http://127.0.0.1:3000. To use the pinned pnpm version without installing it globally, substitute `npx --yes pnpm@10.34.10` for `pnpm`. Keep both servers local. The API has no user authentication. Set CINEXIS_API_URL only in the Next.js server environment to change the FastAPI origin. Never place provider keys in the browser.

The four spotlight titles and curated shelf work without FastAPI. Arrows, touch swipes and the progress segments change the spotlight. Ctrl+K or Cmd+K opens search. Typing searches the bundled titles. Submitting also queries TMDB through FastAPI. Watchlist bookmarks live in localStorage for the current browser origin and can be removed in Library. They are separate from mission event receipts.

Tune picks creates a real manual discovery mission, without model routing. Log viewing writes a viewing. Save answer writes the selected check-in answer. Those actions need a configured backend and can affect future recommendations. Activity shows paginated mission history and daily totals. Library includes paginated records. Taste profile lets you inspect and correct the five preferences. Activity also controls automatic discovery.

## Using Discover

Use FastAPI 0.16.0 with migration 0009. Discover loads the latest completed manual and automatic shortlists when available. Automatic results require a scheduled run from the backend. The spotlight and Curated collection remain local.

Open Tune picks to select specialists or use Filters only. Set one to five picks, runtime, years, language, country and one-search exclusions. A cinema region adds worldwide trending and regional now playing candidates. A temporary mood expires after four hours and affects scoring only where supported film attributes exist. It leaves saved preferences unchanged. Open a mission film for evidence, gaps and possible mismatches.

Replace keeps the slot and records a separate run. Dismiss asks for a reason. Wrong mood and Unavailable apply to that mission. Already seen and Never recommend again exclude the film from future missions. When at least half of a mission poster and caption is exposed for half a second in a visible tab without an app dialog, the browser sends a display receipt. This can affect later automatic discovery even if you never click. Opening Activity alone does not record an impression.

## Using Library

- Watchlist contains removable browser bookmarks. On a mission card, **Save pick** also offers a separate, permanent server record. Open **Saved picks** to review the most recent save for each film and its original evidence. A save alone never rates the film or marks it watched.
- Find a film accepts a title and optional release year. Check the original title and credits for remakes. Log by title can create a manual entry without contacting TMDB. Manual entries do not exclude a TMDB ID from future discovery.
- History shows 12 rows per page in recording order. Filter by status or submit a title search. Edit corrects one record. Rewatch starts a new entry with a fresh rating and date. Local watch times are optional. Leave unknown dates blank.
- If a status change conflicts with a saved answer, review the named questions. Confirming permanently removes those answers and their notes. Cancel preserves them. Changes from another tab can require a new review. Reopen a closed check-in from History.

## Post-watch check-in

Log a viewing or open Library, History and Check-in. The short path saves one answer at a time and suggests up to three questions in total. Stopped viewings start with the reason for stopping. Skip returns to the summary without writing. Finish closes the dialog and keeps only saved answers. To stop prompts for this viewing choose Dismiss questions on the summary. Reopen explicitly from History.

Tell me more lists eligible questions. A moment can include its impact, an optional minute from 0 through 1000 and a private cue up to 180 characters. Cues stay in the local viewing records and never go to a provider. Review answers to edit or remove individual responses. Removal deletes the selected answer and its private details after confirmation. Stale edits require reloading the latest answers. The taste summary compares current evidence with the start of this session or the last explicit reload.

## Taste profile

Open Taste profile from the navigation or your avatar. Select a dimension to inspect the evidence grouped by viewing. Open a title to review that particular check-in. A missing watch date shows the date logged. The marks indicate the preferred level. They do not estimate confidence.

Select a level and save it to give that choice priority in future rankings. Clear correction returns to the eligible check-ins. Forget preference permanently excludes earlier answers for this dimension and clears the correction. It preserves the diary and past recommendations. Editing an excluded answer keeps it excluded. New answers can still contribute. Both actions ask for confirmation. If another tab has changed the profile, reload it and review the new evidence before trying again.

## Activity and automatic discovery

Open Activity, choose Set schedule, and save a local time, an IANA time zone, daily or weekly frequency and search settings. Enable automatic discovery is opt-in. The next slot is shown in the schedule's zone. Mission history uses device time. The daily report uses the configured zone. The server calculates the calendar and handles missed slots.

The web interface does not launch a timer. With a configured backend, run the following from the backend folder on a computer that stays on.

~~~powershell
uv run --locked python -m app.scheduling --watch
~~~

See [local scheduling](../backend/README.md#local-scheduled-discovery) for one-shot checks and Windows Task Scheduler. There is no worker heartbeat or hosted job. A saved schedule alone cannot guarantee execution.

Run now starts a manual mission using the saved search, even during a pause. Retry run reuses its request ID while the panel stays mounted. Check mission history after a reload or ambiguous failure. Pause preserves the schedule cursor. Replacing the search or calendar and turning off automation can cancel unfinished automatic work. Opening one mission lets you inspect the trace and cancel that specific unfinished run. An in-flight request can finish.

The editor accepts ordinary filters and rule-based specialists. Advanced API templates containing routing, temporary context or authored observations are read-only in Activity. Use the backend to manage these settings. A stale change requires reloading the schedule. Daily totals distinguish published picks, distinct films and shown events. Opening a report creates no display receipt.

## Checks

```powershell
pnpm check
pnpm lint
pnpm test
pnpm build
pnpm exec playwright install chromium
pnpm e2e
```

Alternatively set CINEXIS_CHROMIUM to an installed Chromium executable. Playwright runs the production build on 127.0.0.1:3107 with an unreachable API origin and synthetic network fixtures. A successful suite doesn't verify live TMDB or database access.

## Artwork for the local study build

This product uses the TMDB API but is not endorsed or certified by TMDB. Posters and two backdrops come from TMDB. The remaining stills and avatar use the sources below. All artwork belongs to its respective owners. Review the rights and attribution before any public distribution.

- [335984.jpg](https://image.tmdb.org/t/p/w500/gajva2L0rPYkEWjzgFlBXCAVBE5.jpg)
- [157336.jpg](https://image.tmdb.org/t/p/w500/gEU2QniE6E77NI6lCU6MxlNBvIx.jpg)
- [329865.jpg](https://image.tmdb.org/t/p/w500/x2FJsf1ElAgr63Y3PNPtJrcmpoe.jpg)
- [496243.jpg](https://image.tmdb.org/t/p/w500/7IiTTgloJzvGI1TAYymCfbfl3vT.jpg)
- [27205.jpg](https://image.tmdb.org/t/p/w500/oYuLEt3zVCKq57qu2F8dT7NIa6f.jpg)
- [155.jpg](https://image.tmdb.org/t/p/w500/qJ2tW6WMUDux911r6m7haRef0WH.jpg)
- [313369.jpg](https://image.tmdb.org/t/p/w500/uDO8zWDhfWwoFdKS4fzkUJt0Rf0.jpg)
- [414906.jpg](https://image.tmdb.org/t/p/w500/74xTEgt7R36Fpooo50r9T25onhq.jpg)
- [872585.jpg](https://image.tmdb.org/t/p/w500/8Gxv8gSFCU0XGDykEGv7zR1n2ua.jpg)
- [244786.jpg](https://image.tmdb.org/t/p/w500/7fn624j5lj3xTme2SgiLCeuedmO.jpg)
- [603.jpg](https://image.tmdb.org/t/p/w500/f89U3ADr1oiB1s9GkdPOEpXUk5H.jpg)
- [76341.jpg](https://image.tmdb.org/t/p/w500/8tZYtuWezp8JbcsvHYO0O46tFbo.jpg)
- [569094.jpg](https://image.tmdb.org/t/p/w500/8Vt6mWEReuy4Of61Lnj5Xj704m8.jpg)
- [438631.jpg](https://image.tmdb.org/t/p/w500/d5NXSklXo0qyIYkgV94XAgMIckC.jpg)
- [680.jpg](https://image.tmdb.org/t/p/w500/d5iIlFn5s0ImszYzBPb8JPIfbXD.jpg)
- [dunep.jpg](https://image.tmdb.org/t/p/w500/1pdfLvkbY9ohJlCjQH2CZjjYVvJ.jpg)
- [inter.jpg](https://image.tmdb.org/t/p/original/xJHokMbljvjADYdit5fK5VQsXEG.jpg)
- [dune3.jpg](https://image.tmdb.org/t/p/original/jYEW5xZkZk2WTrdbMGAPFuBqbDc.jpg)
- [paul4.jpg](https://images.alphacoders.com/134/1344609.jpeg)
- [k2.jpg](https://wallpapers.com/images/file/blade-runner-2049-officer-k-desert-jl9pg83k2al6ge1b.jpg)
- [k4.jpg](https://wallpaper.forfun.com/fetch/7c/7c02208e2ec18920e2d78725ce86886d.jpeg)