import { test, expect, type Page } from "@playwright/test";
const click = (p: Page, name: string) =>
  p.getByRole("button", { name, exact: true }).click();
test.beforeEach(async ({ page }) => {
  await page.goto("/");
  await page.waitForLoadState("networkidle");
});
test("spotlight switches quickly, watchlist survives reload and Escape closes details", async ({
  page,
}, info) => {
  await expect(page.locator(".spot h1")).toHaveCSS("opacity", "1");
  await page
    .locator(".poster img")
    .evaluateAll((els) =>
      Promise.all(els.map((el) => (el as HTMLImageElement).decode())),
    );
  await page.screenshot({
    path: info.outputPath("discover.jpg"),
    fullPage: true,
  });
  await click(page, "Next spotlight");
  await click(page, "Next spotlight");
  await expect(
    page.getByRole("heading", { name: "Interstellar" }),
  ).toBeVisible();
  await expect(page.locator(".spot .copy")).toHaveCSS("opacity", "1");
  await click(page, "Watchlist");
  await page.reload();
  await page.waitForLoadState("networkidle");
  await click(page, "Library");
  await page.getByRole("button", { name: /^Interstellar/ }).click();
  await expect(page.getByRole("dialog")).toContainText("Christopher Nolan");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await click(page, "Watchlist Interstellar");
  await expect(page.getByText(/Add a film/)).toBeVisible();
});
test("narrow view, reduced motion, missing art and offline search", async ({
  page,
}, info) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.emulateMedia({ reducedMotion: "reduce" });

  await page.reload();
  await page.waitForLoadState("networkidle");
  await page.screenshot({ path: info.outputPath("mobile.jpg") });
  await page.route("**/film/335984.jpg", (r) => r.abort());
  await page.reload();
  await page.waitForLoadState("networkidle");
  await expect(
    page.locator("article").first().locator(".art svg"),
  ).toBeVisible();
  expect(
    await page.evaluate(() => document.body.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await page.getByRole("button", { name: /^Blade Runner/ }).click();
  await expect(page.getByRole("dialog")).toContainText("Officer K");
  await click(page, "Close");
  await page.keyboard.press("Control+k");
  await page.getByRole("searchbox").fill("Dune");
  await click(page, "Search");
  await expect(page.getByText(/TMDB unavailable/)).toBeVisible();
  await expect(page.getByRole("dialog").getByText("2021")).toBeVisible();
});
test("lost response reuses ID, no ending prompt for a stopped viewing, versioned save", async ({
  page,
}) => {
  const ids: string[] = [];
  const record = {
    id: crypto.randomUUID(),
    title: "Test film",
    tmdb_id: 31,
    revision: 1,
    check_in_dismissed: false,
    watched_at: null,
    recorded_at: "2026-10-08T00:00:00Z",
    rating: null,
    status: "stopped",
    learning: [],
    question_version: "2",
    answered_questions: [],
    answers: [],
    preference_summary: {},
    profile_version: 7,
    suggested_question_id: "stopped_reason",
    remaining_questions: [
      {
        id: "stopped_reason",
        prompt: "What made you stop?",
        multiple: false,
        ask_impact: false,
        accepts_scene: true,
        options: ["interrupted", "too_slow"],
      },
    ],
  };
  await page.route("**/api/viewings", (route) => {
    ids.push(route.request().postDataJSON().id);
    return ids.length === 1 ? route.abort() : route.fulfill({ json: record });
  });
  await page.route("**/answers/stopped_reason?expected_version=7", (route) => {
    expect(route.request().postDataJSON()).toEqual({
      choices: ["interrupted"],
    });
    return route.fulfill({
      json: {
        ...record,
        answers: [
          {
            question_id: "stopped_reason",
            choices: ["interrupted"],
            revision: 1,
          },
        ],
        answered_questions: record.remaining_questions,
        profile_version: 8,
        suggested_question_id: null,
        remaining_questions: [],
      },
    });
  });
  await click(page, "Explore film");
  await click(page, "Log viewing");
  await click(page, "Stopped early");
  await click(page, "Save viewing");
  await expect(page.getByRole("dialog").getByRole("alert")).toContainText(
    "Connection lost",
  );
  await click(page, "Save viewing");
  await expect(
    page.getByText("What made you stop?", { exact: true }).first(),
  ).toBeVisible();
  expect(ids[0]).toBe(ids[1]);
  await expect(page.getByRole("dialog")).not.toContainText("ending");
  await click(page, "Interrupted");
  await click(page, "Save answer");
  await expect(page.getByText("Check-in saved")).toBeVisible();
});
test("partial mission is honest about fit and number of results", async ({
  page,
}) => {
  await page.route("**/api/missions", (r) =>
    r.fulfill({
      json: {
        id: crypto.randomUUID(),
        status: "completed",
        reason: null,
        selected_agents: ["thriller"],
        trace: [],
        results: [
          {
            tmdb_id: 31,
            title: "Test signal",
            runtime: null,
            year: null,
            language: null,
            poster_url: "/movies/placeholder.svg",
            fit_label: "unknown",
            coverage: 0,
            explanation: "Matched the filter.",
          },
        ],
      },
    }),
  );
  await page.route("**/api/movies/31", (r) => r.fulfill({ status: 503 }));
  await click(page, "Tune picks");
  await click(page, "Find films");
  await expect(page.getByText(/1 of 5 films/)).toBeVisible();
  await click(page, "Test signal");
  await expect(page.getByRole("dialog")).toContainText("Unknown");
  await expect(page.getByRole("dialog")).toContainText("Matched the filter.");
});
