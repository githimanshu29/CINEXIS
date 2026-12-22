import { expect, test, type Page } from "@playwright/test";
const q = (id: string, prompt: string, options: string[], extra = {}) => ({
  id,
  prompt,
  options,
  multiple: false,
  accepts_scene: false,
  ask_impact: false,
  ...extra,
});
const questions = [
  q("reaction", "How did it feel overall?", ["loved", "mixed", "unsure"]),
  q("liked", "What worked for you?", ["pacing", "acting", "nothing"], {
    multiple: true,
  }),
  q("pacing", "Which pace would you choose for a similar film?", [
    "slow",
    "steady",
    "fast",
    "depends",
  ]),
  q(
    "moment",
    "How did a moment you choose feel?",
    ["curious", "moved", "bored"],
    { multiple: true, ask_impact: true, accepts_scene: true },
  ),
  q("ending", "How did the ending feel?", ["ambiguous", "satisfying"], {
    multiple: true,
    ask_impact: true,
    accepts_scene: true,
  }),
];
const press = async (page: Page, name: string) =>
  page.getByRole("dialog").getByRole("button", { name, exact: true }).click();
type Draft = {
  choices: string[];
  impact?: string;
  minute?: number;
  scene_cue?: string;
};
async function setup(page: Page, stale = false) {
  const row = {
    title: "Night ferry",
    id: crypto.randomUUID(),
    recorded_at: "2026-01-02T12:00:00Z",
    watched_at: null,
    tmdb_id: 301,
    revision: 1,
    rating: null,
    check_in_dismissed: false,
    status: "finished",
  };
  const answers: Record<string, Draft> = {};
  let version = 0;
  const calls: string[] = [];
  function response() {
    const pace = answers.pacing?.choices[0];
    const pending = questions.filter((q) => !(q.id in answers));
    const closed = row.check_in_dismissed;
    return {
      ...row,
      question_version: "2",
      profile_version: version,
      remaining_questions: closed ? [] : pending,
      answered_questions: closed
        ? []
        : questions.filter((q) => q.id in answers),
      answers: Object.entries(answers).map(([id, a]) => ({
        ...a,
        question_id: id,
        revision: 1,
      })),
      suggested_question_id:
        closed || Object.keys(answers).length >= 3 ? null : pending[0].id,
      preference_summary: {
        pacing: {
          preferred: pace ?? null,
          status: pace ? "provisional" : "unknown",
          has_contradiction: false,
          evidence_count: pace || answers.liked ? 1 : 0,
          supporting_views: pace ? 1 : 0,
          opposing_views: 0,
        },
      },
      learning: pace
        ? [
            {
              dimension: "pacing",
              direction: "for",
              question_id: "pacing",
              reason: "Chosen for similar films in this check-in",
            },
          ]
        : [],
      prediction: "FORBIDDEN_FORECAST",
      explanation: "FORBIDDEN_REASON",
    };
  }
  await page.route("**/api/missions/discover", (r) =>
    r.fulfill({ json: { manual: null, scheduled: null } }),
  );
  await page.route("**/api/viewings?*", (r) => r.fulfill({ json: [row] }));
  await page.route("**/api/viewings/" + row.id, (r) => {
    if (r.request().method() === "PATCH") {
      const body = r.request().postDataJSON();
      expect(body.revision).toBe(row.revision);
      row.revision++;
      row.check_in_dismissed = body.check_in_dismissed;
      calls.push("PATCH");
    }
    return r.fulfill({ json: response() });
  });
  await page.route("**/api/viewings/" + row.id + "/answers/**", (r) => {
    const request = r.request();
    const url = new URL(request.url());
    const id = url.pathname.split("/").at(-1)!;
    expect(url.search).toBe("?expected_version=" + version);
    calls.push(request.method() + " " + id);
    if (stale) {
      stale = false;
      version++;
      answers.reaction = { choices: ["mixed"] };
      return r.fulfill({ status: 409 });
    }
    if (request.method() === "PUT") answers[id] = request.postDataJSON();
    else {
      expect(request.method()).toBe("DELETE");
      delete answers[id];
    }
    version++;
    return r.fulfill({ json: response() });
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Library", exact: true }).click();
  await page.getByRole("button", { name: "History", exact: true }).click();
  await page.getByRole("button", { name: "Check-in for Night ferry" }).click();
  await expect(page.getByText("How did it feel overall?")).toBeVisible();
  return { calls, answers };
}
test("guided answers show a memory change, survive an edit, and removal needs confirmation", async ({
  page,
}, info) => {
  const { calls } = await setup(page);
  await press(page, "Loved");
  await press(page, "Save answer");
  await press(page, "Nothing");
  await press(page, "Pacing");
  await expect(page.getByRole("button", { name: "Nothing" })).toHaveAttribute(
    "aria-pressed",
    "false",
  );
  await press(page, "Save answer");
  await expect(page.getByRole("dialog")).not.toContainText("FORBIDDEN");
  await press(page, "Slow");
  await press(page, "Save answer");
  await expect(page.getByText("Slow · Provisional")).toBeVisible();
  await page.screenshot({ path: info.outputPath("memory.jpg") });
  expect(calls).toEqual(["PUT reaction", "PUT liked", "PUT pacing"]);
  await press(page, "Review answers");
  await press(page, "Edit Pacing");
  await expect(page.getByRole("button", { name: "Slow" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await press(page, "Fast");
  await press(page, "Update answer");
  await expect(page.getByText("Fast · Provisional")).toBeVisible();
  await press(page, "Review answers");
  await press(page, "Remove Pacing");
  await press(page, "Cancel");
  expect(calls).toHaveLength(4);
  await press(page, "Remove Pacing");
  await press(page, "Confirm removal");
  await expect(page.getByText("Answer removed")).toBeVisible();
  expect(calls.at(-1)).toBe("DELETE pacing");
  await expect(page.getByText("Fast · Provisional")).toHaveCount(0);
});
test("mobile scene feedback preserves minute zero and allows clearing optional fields", async ({
  page,
}, info) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  const { answers } = await setup(page);
  await press(page, "Tell me more");
  await press(page, "How did a moment you choose feel?");
  await press(page, "Curious");
  await press(page, "Moved");
  await press(page, "Helped");
  await page.getByLabel("Minute").fill("0");
  await page.getByLabel("Private scene cue").fill("  Night platform  ");
  const dialog = page.getByRole("dialog");
  expect(await dialog.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(
    true,
  );
  await page.screenshot({ path: info.outputPath("moment.jpg") });
  await press(page, "Save answer");
  await expect(page.getByText(/No change to your taste/)).toBeVisible();
  expect(answers.moment).toEqual({
    choices: ["curious", "moved"],
    impact: "helped",
    minute: 0,
    scene_cue: "Night platform",
  });
  await press(page, "Review answers");
  await expect(page.getByText("Minute 0")).toBeVisible();
  await press(page, "Edit Moment");
  await expect(page.getByLabel("Private scene cue")).toHaveValue(
    "Night platform",
  );
  await expect(page.getByLabel("Minute")).toHaveValue("0");
  await page.getByLabel("Private scene cue").fill("");
  await page.getByLabel("Minute").fill("");
  await press(page, "Helped");
  await press(page, "Update answer");
  await expect(page.getByText("Answer updated")).toBeVisible();
  expect(answers.moment).toEqual({ choices: ["curious", "moved"] });
});
test("skip is local, dismissal survives reopening until explicit resume", async ({
  page,
}) => {
  const { calls } = await setup(page);
  await press(page, "Skip");
  expect(calls).toEqual([]);
  await press(page, "Dismiss questions for this viewing");
  await expect(page.getByText("Check-in closed")).toBeVisible();
  await press(page, "Finish");
  await page.getByRole("button", { name: "Check-in for Night ferry" }).click();
  await expect(page.getByRole("dialog")).not.toContainText(
    "How did it feel overall?",
  );
  await press(page, "Reopen check-in");
  await expect(page.getByText("How did it feel overall?")).toBeVisible();
  expect(calls).toEqual(["PATCH", "PATCH"]);
});
test("a stale save preserves the draft until explicit reload and never resubmits", async ({
  page,
}) => {
  const { calls } = await setup(page, true);
  await press(page, "Loved");
  await press(page, "Save answer");
  await expect(page.getByRole("dialog").getByRole("alert")).toBeVisible();
  await expect(page.getByRole("button", { name: "Loved" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await press(page, "Discard draft and reload");
  await expect(page.getByText("What worked for you?")).toBeVisible();
  await press(page, "Review answers");
  await expect(page.getByText("Mixed", { exact: true })).toBeVisible();
  expect(calls).toEqual(["PUT reaction"]);
});
