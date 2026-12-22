import { test, expect, type Page } from "@playwright/test";
const press = (page: Page, name: string) =>
  page.getByRole("button", { name, exact: true }).click();
const root = crypto.randomUUID(),
  scheduled = crypto.randomUUID(),
  child = crypto.randomUUID();
const signal = {
  feed: "trending",
  status: "available",
  region: null,
  retrieved_at: new Date().toISOString(),
  matches: [301],
};
function title(id: number) {
  return ["Test signal", "Night ferry", "Silent moon"][id - 301];
}
function film(id: number, mission_id: string, position: number) {
  return {
    mission_id,
    position,
    shown: false,
    tmdb_id: id,
    title: title(id),
    runtime: 96,
    year: 2023,
    language: "ko",
    poster_url: ["/film/335984.jpg", "/film/313369.jpg", "/film/157336.jpg"][
      id - 301
    ],
    signals: id === 301 ? [signal] : [],
    explanation: "Compared two dimensions.",
    coverage: 0.4,
    fit_label: "mixed",
    fit: 0.5,
    caution: "Intensity varies.",
    evidence: ["301/genre/53"],
    contributors: { thriller: ["301/genre/53"] },
    unknown: ["ending_ambiguity"],
    contributions: [
      {
        dimension: "pacing",
        weight: 1,
        compatibility: 0,
        preference_status: "temporary",
        has_contradiction: false,
      },
      {
        dimension: "narrative_complexity",
        weight: 1,
        compatibility: 1,
        preference_status: "explicit",
        has_contradiction: false,
      },
    ],
  };
}
function run(id: string) {
  return {
    id,
    status: "completed",
    trace: [],
    selected_agents: ["thriller"],
    reason: null,
    completed_at: "2026-12-21T18:00:00Z",
    limit: 2,
    hidden_count: 0,
    signals: [signal],
    results: [film(301, id, 1), film(302, id, 2)],
  };
}
test("switching sources, real visibility, swap ownership and scoped dismissal", async ({
  page,
}, info) => {
  const home = {
    manual: run(root),
    scheduled: { ...run(scheduled), completed_at: "2026-12-22T18:00:00Z" },
  };
  const events: {
    id: string;
    kind: string;
    position: number;
    tmdb_id: number;
    reason?: string;
  }[] = [];
  await page.setViewportSize({ width: 1280, height: 640 });
  await page.route("**/api/missions/discover", (r) =>
    r.fulfill({ json: home }),
  );
  await page.route("**/events", (r) => {
    const data = r.request().postDataJSON(),
      id = r.request().url().split("/").at(-2)!;
    events.push({ ...data, id });
    return r.fulfill({ json: { ...data, mission_id: id } });
  });
  await page.route("**/api/movies/301", (r) => r.fulfill({ status: 503 }));
  await page.route("**/replacement", (r) => {
    expect(r.request().postDataJSON().replace_tmdb_id).toBe(302);
    expect(r.request().url()).toContain(scheduled);
    return r.fulfill({
      json: { ...run(child), results: [film(303, child, 1)] },
    });
  });
  await page.goto("/");
  await expect(page.getByRole("button", { name: "Automatic" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await page.waitForLoadState("networkidle");
  expect(events).toHaveLength(0);
  await page.getByText("Mission picks").scrollIntoViewIfNeeded();
  await page
    .getByRole("button", { name: "Replace Night ferry" })
    .scrollIntoViewIfNeeded();
  await expect.poll(() => events.length).toBe(2);
  expect(events.every((e) => e.id === scheduled && e.kind === "shown")).toBe(
    true,
  );
  await page.screenshot({ path: info.outputPath("shelf.jpg") });
  await press(page, "Test signal");
  await expect(page.getByRole("dialog")).toContainText(
    "Possible mismatch · Pacing",
  );
  await page.getByText("Missing data and sources").click();
  await expect(page.getByRole("dialog")).toContainText("301/genre/53");
  await expect(page.getByText("TMDB #301")).toBeVisible();
  await press(page, "Close");
  await press(page, "Replace Night ferry");
  await expect(page.getByText("Silent moon")).toBeVisible();
  await expect
    .poll(() => events.some((e) => e.id === child && e.position === 2))
    .toBe(true);
  await press(page, "Dismiss Silent moon");
  await page.getByLabel("Why hide this film?").selectOption("never_show_again");
  await press(page, "Confirm");
  await expect(page.getByText("Silent moon")).toHaveCount(0);
  expect(events.at(-1)).toMatchObject({
    id: child,
    tmdb_id: 303,
    kind: "dismissed",
    reason: "never_show_again",
  });
  await press(page, "Manual");
  await expect(page.getByText("Night ferry")).toBeVisible();
  await press(page, "Curated");
  await expect(page.getByText("Curated picks")).toBeVisible();
});
test("mobile tuning validates years and retries the identical temporary request", async ({
  page,
}, info) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const bodies: Record<string, unknown>[] = [];
  await page.route("**/api/missions/discover", (r) =>
    r.fulfill({ json: { manual: null, scheduled: null } }),
  );
  await page.route("**/api/missions", (r) => {
    bodies.push(r.request().postDataJSON());
    return bodies.length === 1
      ? r.abort()
      : r.fulfill({
          json: {
            ...run(root),
            results: [],
            selected_agents: [],
            signals: [],
            rejected: { 301: "year", 302: "runtime" },
          },
        });
  });
  await page.goto("/");
  await page.waitForLoadState("networkidle");
  await press(page, "Tune picks");
  await press(page, "Slow burn");
  await expect(
    page.getByText("Temporary for four hours.", { exact: false }),
  ).toBeVisible();
  const dialog = page.getByRole("dialog");
  expect(await dialog.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(
    true,
  );
  await page.screenshot({ path: info.outputPath("tuning.jpg") });
  await press(page, "Filters only");
  await page.getByText("More filters").click();
  await page.getByLabel("From year").fill("2010");
  await page.getByLabel("Through year").fill("1990");
  await press(page, "Find films");
  await expect(dialog).toContainText("Start year");
  expect(bodies).toHaveLength(0);
  await page.getByLabel("Through year").fill("2023");
  await page.getByLabel("Country of origin").fill("kr");
  await page.getByLabel("Original language").fill("KO");
  await page.getByLabel("Exclude TMDB film IDs").fill("311, 312,311");
  await page.getByText("Trending and in cinemas").click();
  await page.getByLabel("Now playing region").fill("in");
  await press(page, "Find films");
  await press(page, "Retry mission");
  await expect(page.getByText(/No further verified matches/)).toContainText(
    "1 runtime",
  );
  expect(bodies[0]).toEqual(bodies[1]);
  expect(bodies[1]).toMatchObject({
    intent: "filters",
    year_from: 2010,
    year_to: 2023,
    origin_country: "KR",
    original_language: "ko",
    exclude: [311, 312],
    signals_region: "IN",
    context: {
      preferences: { pacing: "slow", psychological_tension: "moderate" },
    },
  });
  expect(bodies[1]).not.toHaveProperty("agents");
  expect(bodies[1]).not.toHaveProperty("routing");
});
test("exclude the current list once and deduplicate manual exclusions", async ({
  page,
}) => {
  await page.route("**/api/missions/discover", (r) =>
    r.fulfill({ json: { manual: run(root), scheduled: null } }),
  );
  await page.route("**/events", (r) => r.abort());
  await page.route("**/api/missions", (r) =>
    r.fulfill({ json: { ...run(child), results: [] } }),
  );
  await page.goto("/");
  await expect(page.getByText("Mission picks")).toBeVisible();
  await press(page, "Tune picks");
  await page.getByText("More filters").click();
  await page.getByLabel("Exclude the current picks").check();
  await page.getByLabel("Exclude TMDB film IDs").fill("302, 309,");
  const request = page.waitForRequest("**/api/missions");
  await press(page, "Find films");
  expect((await request).postDataJSON().exclude).toEqual([301, 302, 309]);
  await expect(page.getByText(/No further verified matches/)).toBeVisible();
});
test("a failed swap or dismissal leaves the previous picks usable", async ({
  page,
}) => {
  await page.route("**/api/missions/discover", (r) =>
    r.fulfill({ json: { manual: run(root), scheduled: null } }),
  );
  await page.route("**/replacement", (r) =>
    r.fulfill({ json: { ...run(child), results: [] } }),
  );
  await page.route("**/events", (r) => r.fulfill({ status: 409 }));
  await page.goto("/");
  await press(page, "Replace Test signal");
  await expect(page.getByText(/Kept your original/)).toBeVisible();
  await press(page, "Dismiss Test signal");
  await press(page, "Confirm");
  await expect(page.getByText(/These picks changed/)).toBeVisible();
  await expect(page.getByText("Test signal", { exact: true })).toBeVisible();
});
