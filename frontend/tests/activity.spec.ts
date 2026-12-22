import { test, expect, type Page } from "@playwright/test";
const button = (page: Page, name: string) =>
  page.getByRole("button", { name, exact: true });
const id = "00000000-0000-4000-8000-000000000021";
const when = "2026-12-21T13:30:00Z";
const settings = {
  enabled: false,
  paused: false,
  frequency: "daily",
  weekday: null,
  timezone: "UTC",
  local_time: "19:00",
  mission: {
    intent: "thriller",
    agents: null,
    max_runtime: null,
    limit: 5,
    routing: null,
    context: null,
    signals_region: null,
    observations: [],
    exclude: [],
    diversify_languages: false,
  },
};
const summary = {
  id,
  created_at: when,
  scheduled_for: null,
  status: "running",
  result_count: 0,
  catalogue_calls: 2,
  selected_agents: ["thriller", "sci_fi"],
  reason: null,
  routing_mode: null,
  model_attempts: 0,
};
const detail = {
  ...summary,
  attempts: 1,
  graph_version: "manual-2",
  failures: [],
  results: [],
  trace: [
    { node: "thriller", action: "supported", tmdb_id: 301, elapsed_ms: 2 },
  ],
};
const totals = {
  day: "2026-12-21",
  timezone: "UTC",
  manual: 3,
  scheduled: 1,
  statuses: { completed: 3, running: 1 },
  attempts: 4,
  catalogue_calls: 27,
  published_cards: 12,
  distinct_films: 10,
  agent_runs: { thriller: 2 },
  shown: 6,
  saved: 2,
  dismissed: 1,
  ignored: 0,
};
async function setup(
  page: Page,
  { stale = false, advanced = false, offline = false } = {},
) {
  let current = {
    revision: 0,
    settings: {
      ...settings,
      mission: {
        ...settings.mission,
        ...(advanced ? { routing: { use_model: true } } : {}),
      },
    },
    next_run_at: null as string | null,
    last_mission_id: null,
    last_status: null,
    last_slot: null,
  };
  const writes: (typeof current)[] = [];
  await page.route("**/api/missions/discover", (r) =>
    r.fulfill({ json: { manual: null, scheduled: null } }),
  );
  await page.route("**/api/autonomy", (r) => {
    if (offline) {
      offline = false;
      return r.fulfill({ status: 503 });
    }
    if (r.request().method() === "PUT") {
      const body = r.request().postDataJSON();
      writes.push(body);
      if (stale) {
        current = {
          ...current,
          revision: 4,
          settings: { ...current.settings, local_time: "21:31" },
        };
        return r.fulfill({ status: 409 });
      }
      expect(body.revision).toBe(current.revision);
      current = {
        ...current,
        ...body,
        revision: current.revision + 1,
        next_run_at: body.settings.enabled ? when : null,
      };
    }
    return r.fulfill({ json: current });
  });
  await page.route("**/api/activity/daily*", (r) =>
    r.fulfill({
      json: {
        ...totals,
        timezone: current.settings.timezone,
        ...(r.request().url().includes("day=")
          ? { day: "2026-12-20", published_cards: 39 }
          : {}),
      },
    }),
  );
  await page.route("**/api/missions?*", (r) => {
    const params = new URL(r.request().url()).searchParams;
    return r.fulfill({
      json: params.has("status")
        ? []
        : params.get("scheduled") === "true"
          ? [{ ...summary, scheduled_for: when }]
          : Number(params.get("offset"))
            ? [{ ...summary, status: "failed" }]
            : Array.from({ length: 9 }, (_, i) => ({
                ...summary,
                id: id.slice(0, -1) + i,
                status: i === 1 ? "running" : "completed",
                result_count: i === 1 ? 0 : 4,
                scheduled_for: i % 2 ? null : when,
              })),
    });
  });
  await page.goto("/");
  await page.waitForLoadState("networkidle");
  await button(page, "Activity").click();
  return writes;
}
test("weekly schedule preserves revision, Monday zero, pause cursor and explicit disable", async ({
  page,
}, info) => {
  const writes = await setup(page);
  await button(page, "Set schedule").click();
  await expect(page.getByLabel("Enable automatic discovery")).not.toBeChecked();
  await page.getByLabel("Enable automatic discovery").check();
  await page.getByLabel("Frequency").selectOption("weekly");
  await page.getByLabel("Weekday").selectOption("0");
  await page.getByLabel("Time zone", { exact: true }).fill("Asia/Kolkata");
  await button(page, "Sci-Fi").click();
  await page.getByLabel("Sci-Fi focus").selectOption("relationships");
  await page.getByLabel("Maximum runtime").fill("128");
  await button(page, "Save schedule").click();
  await button(page, "Pause schedule").click();
  await expect(button(page, "Resume schedule")).toBeVisible();
  await expect(page.getByText(/Paused at slot/)).toBeVisible();
  await expect(page.locator(".run-row")).toHaveCount(8);
  await page.screenshot({
    path: info.outputPath("activity.jpg"),
    fullPage: true,
  });
  expect(writes[0]).toMatchObject({
    revision: 0,
    settings: {
      frequency: "weekly",
      weekday: 0,
      enabled: true,
      timezone: "Asia/Kolkata",
      mission: { max_runtime: 128, sci_fi_focus: "relationships" },
    },
  });
  expect(writes[1]).toEqual({
    revision: 1,
    settings: { ...writes[0].settings, paused: true },
  });
  await button(page, "Resume schedule").click();
  await expect(button(page, "Pause schedule")).toBeVisible();
  await button(page, "Turn off").click();
  await button(page, "Keep schedule").click();
  expect(writes).toHaveLength(3);
  await button(page, "Turn off").click();
  await button(page, "Confirm turn off").click();
  await expect(button(page, "Set schedule")).toBeVisible();
  expect(writes[3]).toMatchObject({
    revision: 3,
    settings: { paused: false, enabled: false },
  });
});
test("stale schedule is never replayed and reload discards the old draft", async ({
  page,
}) => {
  const writes = await setup(page, { stale: true });
  await button(page, "Set schedule").click();
  await button(page, "Save schedule").click();
  await expect(button(page, "Save schedule")).toBeDisabled();
  await button(page, "Reload schedule").click();
  await expect(page.locator(".clock-face")).toContainText("21:31");
  expect(writes).toHaveLength(1);
});
test("a lost manual run response reuses its UUID and never changes the schedule", async ({
  page,
}) => {
  const bodies: { id: string }[] = [];
  await page.route("**/api/missions", (r) => {
    const b = r.request().postDataJSON();
    bodies.push(b);
    return bodies.length === 1
      ? r.fulfill({ status: 504 })
      : r.fulfill({ json: { ...detail, id: b.id, status: "completed" } });
  });
  const writes = await setup(page);
  await button(page, "Run now").click();
  await button(page, "Retry run").click();
  await expect(
    page.getByRole("button", { name: /View manual run.*Completed/ }),
  ).toBeVisible();
  await button(page, "Run now").click();
  await expect.poll(() => bodies.length).toBe(3);
  expect(bodies[1]).toEqual(bodies[0]);
  expect(bodies[2].id).not.toBe(bodies[0].id);
  expect(bodies[0]).not.toHaveProperty("routing");
  expect(writes).toHaveLength(0);
});
test("mission trace separates selected and executed specialists and cancellation needs consent", async ({
  page,
}) => {
  let cancelled = false;
  await page.route("**/api/missions/" + id, (r) =>
    r.fulfill({
      json: { ...detail, status: cancelled ? "cancelled" : "running" },
    }),
  );
  await page.route("**/api/missions/" + id + "/cancel", (r) => {
    cancelled = true;
    return r.fulfill({ json: { ...detail, status: "cancelled" } });
  });
  await setup(page);
  await page.locator(".run-row").nth(1).click();
  const modal = page.getByRole("dialog");
  await expect(modal.getByText(/Recorded steps/)).toHaveText(
    "Recorded steps · Thriller",
  );
  await modal.getByText("Execution trace").click();
  await expect(modal.getByText(/#301/)).toBeVisible();
  await button(page, "Cancel mission").click();
  await button(page, "Keep mission").click();
  expect(cancelled).toBe(false);
  await button(page, "Cancel mission").click();
  await button(page, "Confirm cancellation").click();
  await expect(
    modal.getByText("Cancelled", { exact: true }).first(),
  ).toBeVisible();
  await expect(button(page, "Cancel mission")).toHaveCount(0);
});
test("mobile filters, recovery and report day stay independent of an advanced template", async ({
  page,
}, info) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await setup(page, { offline: true, advanced: true });
  await button(page, "Retry schedule").click();
  await expect(page.getByText(/advanced API settings/)).toBeVisible();
  await expect(button(page, "Run now")).toHaveCount(0);
  await button(page, "Older").click();
  await expect(page.locator(".run-row")).toHaveCount(1);
  await button(page, "Newer").click();
  await page.getByLabel("Mission source").selectOption("true");
  await expect(page.locator(".run-row")).toHaveCount(1);
  await page.getByLabel("Mission status").selectOption("failed");
  await expect(page.getByText("No matching missions.")).toBeVisible();
  await page.getByLabel("Report date").fill("2026-12-20");
  await expect(page.locator(".day-totals")).toContainText("39");
  await page.getByText("Daily breakdown").press("Enter");
  await expect(page.getByText("Events on this date")).toBeVisible();
  await page.screenshot({
    path: info.outputPath("activity-mobile.jpg"),
    fullPage: true,
  });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
});

test("mobile editor keeps automation off and rejects reversed years before saving filters", async ({
  page,
}, info) => {
  await page.setViewportSize({ width: 360, height: 740 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  const writes = await setup(page);
  await button(page, "Set schedule").click();
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("button", { name: "Thriller", exact: true }).click();
  await dialog.getByLabel("Frequency").selectOption("weekly");
  await dialog.getByLabel("Weekday").selectOption("6");
  await dialog.getByLabel("Frequency").selectOption("daily");
  await dialog.getByLabel("Local time").fill("00:00");
  await dialog
    .getByLabel("Time zone", { exact: true })
    .fill("America/Argentina/Buenos_Aires");
  await dialog.getByText("Years, regions and exclusions").click();
  await dialog.getByLabel("From year").fill("2100");
  await dialog.getByLabel("Through year").fill("1999");
  await button(page, "Save schedule").click();
  await expect(dialog.getByRole("alert")).toContainText("year range");
  expect(writes).toHaveLength(0);
  await dialog.getByLabel("From year").fill("1999");
  await dialog.getByLabel("Origin country").fill("kr");
  await dialog.getByLabel("Exclude TMDB IDs").fill("22, 303");
  await button(page, "Save schedule").click();
  await expect(dialog).toHaveCount(0);
  const clock = page.locator(".clock-face time");
  await expect(clock).toHaveText("00:00");
  expect(
    await clock.evaluate(
      (el) =>
        el.clientHeight <= parseFloat(getComputedStyle(el).lineHeight) + 1,
    ),
  ).toBe(true);
  expect(writes[0]).toMatchObject({
    settings: {
      weekday: null,
      frequency: "daily",
      enabled: false,
      mission: {
        intent: "filters",
        year_from: 1999,
        year_to: 1999,
        origin_country: "KR",
        exclude: [22, 303],
      },
    },
  });
  await page.screenshot({
    path: info.outputPath("activity-phone.jpg"),
    fullPage: true,
  });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
});
