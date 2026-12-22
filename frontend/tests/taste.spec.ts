import { test, expect, type Page } from "@playwright/test";
import { fixture, first, second, emptyPreference } from "./taste-fixture";

const button = (page: Page, name: string) =>
  page.getByRole("button", { name, exact: true });
async function open(page: Page, data = fixture(), offline = false) {
  await page.route("**/api/missions/discover", (r) =>
    r.fulfill({ json: { manual: null, scheduled: null } }),
  );
  await page.route("**/api/profile", (r) =>
    offline ? r.fulfill({ status: 503 }) : r.fulfill({ json: data }),
  );
  await page.goto("/");
  await page.waitForLoadState("networkidle");
  await button(page, "Taste profile").click();
  return () => {
    offline = false;
  };
}
test("correct, clear and forget one dimension without losing other evidence", async ({
  page,
}, info) => {
  const data = fixture();
  const calls: unknown[] = [];
  await page.route("**/api/preferences/pacing?*", (r) => {
    const req = r.request(),
      url = new URL(req.url());
    calls.push([req.method(), url.search, req.postData()]);
    if (req.method() === "DELETE") {
      data.forgotten_through.pacing = data.version;
      data.preferences.pacing = emptyPreference("pacing");
      delete data.sources[second];
    } else {
      const choice = req.postDataJSON().choice;
      data.preferences.pacing = fixture().preferences.pacing;
      if (choice)
        Object.assign(data.preferences.pacing, {
          preferred: choice,
          status: "explicit",
          supporting_views: 1,
          opposing_views: 1,
        });
    }
    data.version++;
    return r.fulfill({ json: data });
  });
  await open(page, data);
  const panel = page.locator("#taste-panel");
  await expect(panel.getByText("Conflicting answers")).toBeVisible();
  await expect(panel.locator(".taste-source")).toHaveCount(2);
  await expect(panel.locator(".observation")).toHaveCount(3);
  await page.screenshot({ path: info.outputPath("taste.jpg"), fullPage: true });
  const press = (s: string) => button(page, s).click();
  await press("Forget preference");
  await press("Cancel");
  await press("Slow");
  expect(calls).toEqual([]);
  await press("Save preference");
  await expect(panel.getByText(/Some check-ins disagree/)).toBeVisible();
  await press("Clear correction");
  await press("Confirm clear");
  await expect(panel.getByText("Conflicting answers")).toBeVisible();
  await press("Forget preference");
  await press("Confirm forget");
  await expect(
    panel.getByText(/Earlier answers through profile v6/),
  ).toBeVisible();
  await expect(panel.locator(".taste-source")).toHaveCount(0);
  await page.getByRole("button", { name: /^Ending ambiguity/ }).click();
  await expect(panel.locator(".taste-source")).toHaveCount(1);
  expect(calls).toEqual([
    ["PATCH", "?expected_version=4", '{"choice":"slow"}'],
    ["PATCH", "?expected_version=5", '{"choice":null}'],
    ["DELETE", "?expected_version=6", null],
  ]);
});
test("stale forget requires a reload and fresh consent", async ({ page }) => {
  const data = fixture();
  let writes = 0;
  await page.route("**/api/preferences/**", (r) => {
    writes++;
    data.version++;
    Object.assign(data.preferences.pacing, {
      preferred: "fast",
      status: "explicit",
      supporting_views: 1,
      opposing_views: 1,
    });
    return r.fulfill({ status: 409 });
  });
  await open(page, data);
  await button(page, "Forget preference").click();
  await button(page, "Confirm forget").click();
  await expect(page.locator("#taste-panel").getByRole("alert")).toContainText(
    "Your profile changed elsewhere",
  );
  await expect(button(page, "Confirm forget")).toBeDisabled();
  await button(page, "Reload profile").click();
  await expect(button(page, "Fast")).toHaveAttribute("aria-pressed", "true");
  await expect(button(page, "Confirm forget")).toHaveCount(0);
  expect(writes).toBe(1);
});
test("open the second check-in directly even when both titles match", async ({
  page,
}) => {
  const data = fixture();
  await page.route("**/api/viewings/" + second, (r) =>
    r.fulfill({
      json: {
        ...data.sources[second],
        id: second,
        status: "finished",
        revision: 1,
        check_in_dismissed: false,
        rating: null,
        question_version: "2",
        profile_version: 4,
        answers: [{ question_id: "pacing", choices: ["fast"], revision: 1 }],
        answered_questions: [
          {
            id: "pacing",
            prompt: "Which pace?",
            options: ["slow", "steady", "fast", "depends"],
            multiple: false,
            ask_impact: false,
            accepts_scene: false,
          },
        ],
        remaining_questions: [],
        suggested_question_id: null,
        learning: [],
        preference_summary: {},
      },
    }),
  );
  await open(page, data);
  await page
    .getByRole("button", { name: /^Review check-in for Night ferry/ })
    .nth(1)
    .click();
  await expect(
    page.getByRole("dialog").getByText("Saved answers"),
  ).toBeVisible();
  await expect(button(page, "Edit Pacing")).toBeVisible();
});
test("recover from an offline profile and navigate with the keyboard on a narrow screen", async ({
  page,
}, info) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  const data = fixture();
  data.sources[first].title = "Unbroken".repeat(30);
  const recover = await open(page, data, true);
  await expect(button(page, "Retry")).toBeVisible();
  recover();
  await button(page, "Retry").click();
  await expect(page.locator(".taste-source")).toHaveCount(2);
  const noOverflow = async () =>
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
  await noOverflow();
  await page.getByRole("button", { name: /^Story complexity/ }).press("Enter");
  await expect(page.locator("#taste-panel")).toBeFocused();
  await button(page, "Straightforward").press("Enter");
  await noOverflow();
  await page.screenshot({
    path: info.outputPath("taste-mobile.jpg"),
    fullPage: true,
  });
  await button(page, "Cancel").click();
  await button(page, "All preferences").click();
  await expect(
    page.getByRole("button", { name: /^Story complexity/ }),
  ).toBeFocused();
});

test("a first preference can be set at version zero without claiming evidence", async ({
  page,
}) => {
  const data = fixture();
  data.preferences.pacing = emptyPreference("pacing");
  data.preferences.ending_ambiguity = emptyPreference("ending_ambiguity");
  data.sources = {};
  data.version = 0;
  await page.route("**/api/preferences/pacing?expected_version=0", (r) => {
    data.version = 1;
    Object.assign(data.preferences.pacing, {
      preferred: r.request().postDataJSON().choice,
      status: "explicit",
    });
    return r.fulfill({ json: data });
  });
  await open(page, data);
  await expect(button(page, "Find a film to log")).toBeVisible();
  await expect(button(page, "Forget preference")).toHaveCount(0);
  await button(page, "Steady").click();
  await button(page, "Save preference").click();
  await expect(page.getByText("Pacing set to Steady.")).toBeVisible();
  await expect(page.getByText("No check-in evidence yet")).toBeVisible();
  await button(page, "Forget preference").click();
  data.version = 2;
  data.preferences.pacing = emptyPreference("pacing");
  await button(page, "Refresh taste profile").click();
  await expect(button(page, "Confirm forget")).toHaveCount(0);
  await expect(button(page, "Steady")).toHaveAttribute("aria-pressed", "false");
  await expect(page.getByText("Pacing set to Steady.")).toHaveCount(0);
});
