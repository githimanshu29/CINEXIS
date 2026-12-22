import { test, expect, type Page } from "@playwright/test";
const press = (p: Page, name: string) =>
  p.getByRole("button", { name, exact: true }).click();
const time = "2026-01-03T09:10:42Z";
const film = {
  id: crypto.randomUUID(),
  tmdb_id: 301,
  title: "Night ferry",
  status: "watching",
  recorded_at: time,
  watched_at: time,
  check_in_dismissed: false,
  rating: 8.5,
  revision: 3,
};
const answer = {
  ...film,
  remaining_questions: [],
  suggested_question_id: null,
  profile_version: 0,
  learning: [],
  question_version: "2",
  answered_questions: [],
  answers: [],
  preference_summary: {},
};
const header = "**/api/missions/discover";
test("a mission save survives refresh, retries and keeps evidence separate from bookmarks", async ({
  page,
}) => {
  const id = crypto.randomUUID();
  const card = {
    tmdb_id: 301,
    title: film.title,
    year: 2002,
    runtime: 100,
    language: "ko",
    poster_url: "/film/335984.jpg",
    explanation: "Tension supported by two answers.",
  };
  const run = {
    id,
    selected_agents: [],
    completed_at: time,
    limit: 1,
    hidden_count: 0,
  };
  let attempts = 0;
  await page.route(header, (r) =>
    r.fulfill({
      json: {
        manual: {
          ...run,
          results: [
            {
              ...card,
              position: 1,
              shown: true,
              mission_id: id,
              saved: attempts === 2,
              signals: [],
            },
          ],
        },
        scheduled: null,
      },
    }),
  );
  await page.route("**/api/missions/" + id + "/events", (r) => {
    const data = r.request().postDataJSON();
    expect(data).toEqual({ tmdb_id: 301, kind: "saved" });
    return ++attempts === 1
      ? r.abort()
      : r.fulfill({ json: { ...data, mission_id: id } });
  });
  await page.route("**/api/missions/saved?*", (r) =>
    r.fulfill({ json: [{ card, mission_id: id, saved_at: time }] }),
  );
  await page.route("**/api/movies/301", (r) => r.abort());
  await page.goto("/");
  await press(page, "Save pick Night ferry");
  await expect(page.getByText(/Connection lost/)).toBeVisible();
  await press(page, "Save pick Night ferry");
  await expect(page.getByText("In Saved picks")).toBeVisible();
  await page.reload();
  await expect(page.getByText("In Saved picks")).toBeVisible();
  await press(page, "Library");
  await expect(page.getByText(/Add a film/)).toBeVisible();
  await press(page, "Saved picks");
  await press(page, film.title);
  await expect(page.getByText(card.explanation)).toBeVisible();
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Watchlist", exact: true })
    .click();
  await press(page, "Close");
  await press(page, "Watchlist 1");
  await press(page, "Watchlist Night ferry");
  await press(page, "Saved picks");
  await expect(page.getByText(film.title)).toBeVisible();
  expect(attempts).toBe(2);
});
test("history edits one revision and a rewatch creates a separate unrated viewing", async ({
  page,
}, info) => {
  const writes: Record<string, unknown>[] = [];
  let current = film;
  await page.route(header, (r) =>
    r.fulfill({ json: { manual: null, scheduled: null } }),
  );
  await page.route("**/api/viewings?*", (r) =>
    r.fulfill({
      json: [
        current,
        {
          ...film,
          id: crypto.randomUUID(),
          title: "The silent archive",
          status: "stopped",
          rating: null,
          watched_at: null,
        },
      ],
    }),
  );
  await page.route("**/api/viewings/" + film.id, (r) => {
    expect(r.request().method()).toBe("PATCH");
    const data = r.request().postDataJSON();
    writes.push(data);
    current = { ...current, ...data, revision: 4 };
    return r.fulfill({ json: { ...answer, ...current } });
  });
  await page.route("**/api/viewings", (r) => {
    const data = r.request().postDataJSON();
    writes.push(data);
    return r.fulfill({
      json: { ...answer, ...data, revision: 1, rating: null },
    });
  });
  await page.goto("/");
  await press(page, "Library");
  await expect(page.getByText(/Add a film/)).toBeVisible();
  await page.waitForLoadState("networkidle");
  await page.screenshot({ path: info.outputPath("library.jpg") });
  await press(page, "History");
  await expect(page.getByText("The silent archive")).toBeVisible();
  await press(page, "Edit Night ferry");
  await press(page, "Finished");
  await page.getByLabel("Rating (optional)").selectOption("");
  await press(page, "Save changes");
  await expect(page.getByText("Viewing saved")).toBeVisible();
  expect(writes[0]).toEqual({ revision: 3, status: "finished", rating: null });
  await press(page, "Finish");
  await press(page, "Rewatch Night ferry");
  await expect(page.getByLabel("Rating (optional)")).toHaveValue("");
  await press(page, "Save rewatch");
  await expect(page.getByText("Viewing saved")).toBeVisible();
  expect(writes[1]).toEqual({
    id: expect.any(String),
    status: "finished",
    tmdb_id: 301,
  });
  expect(writes[1].id).not.toBe(film.id);
});
test("mobile pagination, literal search, conflicting edit and manual log", async ({
  page,
}, info) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  const long = "雨".repeat(200);
  const rows = [
    film,
    ...Array.from({ length: 12 }, (_, i) => ({
      ...film,
      id: crypto.randomUUID(),
      title: i === 0 ? long : "Ferry " + i,
    })),
  ];
  await page.route(header, (r) =>
    r.fulfill({ json: { manual: null, scheduled: null } }),
  );
  await page.route("**/api/viewings?*", (r) => {
    const p = new URL(r.request().url()).searchParams;
    if (
      p.get("title") === "100%_Film" &&
      p.get("status") === "watching" &&
      p.get("offset") === "0"
    )
      return r.fulfill({ json: [film] });
    return r.fulfill({ json: rows.slice(Number(p.get("offset"))) });
  });
  await page.route("**/api/viewings/" + film.id, (r) =>
    r.fulfill({ status: 409 }),
  );
  await page.route("**/api/viewings", (r) => {
    const data = r.request().postDataJSON();
    expect(data).toEqual({
      id: expect.any(String),
      title: "Rain",
      status: "stopped",
      watched_at: expect.stringMatching(/Z$/),
      rating: 5.5,
    });
    return r.fulfill({ json: { ...answer, ...data, tmdb_id: null } });
  });
  await page.goto("/");
  await press(page, "Library");
  await press(page, "History");
  await expect(page.getByText(long)).toBeVisible();
  expect(
    await page.evaluate(() => document.body.scrollWidth),
  ).toBeLessThanOrEqual(375);
  await page.screenshot({ path: info.outputPath("history.jpg") });
  await press(page, "Older");
  await expect(page.getByText("Ferry 11", { exact: true })).toBeVisible();
  await page.getByLabel("Filter history by status").selectOption("watching");
  await page.getByLabel("Search history by title").fill("100%_Film");
  await press(page, "Search history");
  await expect(page.locator(".view-row")).toHaveCount(1);
  await press(page, "Edit Night ferry");
  await press(page, "Stopped early");
  await press(page, "Save changes");
  await expect(page.getByRole("dialog").getByRole("alert")).toContainText(
    "Reopen",
  );
  await press(page, "Cancel");
  await press(page, "Log by title");
  await page.getByLabel("Film title").fill("  Rain ");
  await press(page, "Stopped early");
  await page.getByLabel("Rating (optional)").selectOption("5.5");
  await page.getByLabel("Watched at (optional)").fill("2024-02-29T14:22");
  await page.screenshot({ path: info.outputPath("manual.jpg") });
  await press(page, "Save viewing");
  await expect(page.getByText("Viewing saved")).toBeVisible();
});
test("year distinguishes editions and passes with original-language title", async ({
  page,
}) => {
  await page.route(header, (r) =>
    r.fulfill({ json: { manual: null, scheduled: null } }),
  );
  await page.route("**/api/movies/search?*", (r) => {
    const p = new URL(r.request().url()).searchParams;
    expect(p.get("year")).toBe("2008");
    expect(p.get("query")).toBe("雨");
    return r.fulfill({
      json: {
        results: [
          {
            title: "Rain",
            original_title: "雨",
            tmdb_id: 20,
            release_year: 2008,
            poster_url: "/movies/placeholder.svg",
          },
        ],
      },
    });
  });
  await page.goto("/");
  await press(page, "Library");
  await press(page, "Find a film");
  await page.getByLabel("Movie title").fill("雨");
  await page.getByLabel("Release year").fill("2008");
  await press(page, "Search");
  await expect(page.getByText("雨 · 2008")).toBeVisible();
});

test("status changes require renewed consent if incompatible answers change", async ({
  page,
}) => {
  const requests: Record<string, unknown>[] = [];
  await page.route(header, (r) =>
    r.fulfill({ json: { manual: null, scheduled: null } }),
  );
  await page.route("**/api/viewings?*", (r) =>
    r.fulfill({ json: [{ ...film, status: "stopped" }] }),
  );
  await page.route("**/api/viewings/" + film.id, (r) => {
    requests.push(r.request().postDataJSON());
    if (requests.length <= 2)
      return r.fulfill({
        status: 409,
        json: {
          detail: {
            code: "incompatible_answers",
            questions: ["stopped_reason"],
            profile_version: requests.length,
          },
        },
      });
    return r.fulfill({ json: { ...answer, status: "finished", revision: 4 } });
  });
  await page.goto("/");
  await press(page, "Library");
  await press(page, "History");
  await press(page, "Edit Night ferry");
  await press(page, "Finished");
  await press(page, "Save changes");
  const confirm = page.getByLabel(
    "Remove the listed answers and update my profile",
  );
  const submit = page.getByRole("button", { name: "Remove answers and save" });
  await expect(page.getByText("Stopped reason")).toBeVisible();
  await expect(submit).toBeDisabled();
  expect(requests).toEqual([{ revision: 3, status: "finished" }]);
  await confirm.check();
  await submit.click();
  await expect(confirm).not.toBeChecked();
  await expect(submit).toBeDisabled();
  await confirm.check();
  await submit.click();
  await expect(page.getByText("Viewing saved")).toBeVisible();
  expect(requests.slice(1).map((v) => v.confirmed_removal_at_version)).toEqual([
    1, 2,
  ]);
});
