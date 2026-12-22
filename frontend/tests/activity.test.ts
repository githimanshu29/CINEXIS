import { it, expect, vi } from "vitest";
import { GET, PUT, POST } from "../src/app/api/[...path]/route";
import {
  activityParams,
  update,
  editableTemplate,
  agentsOf,
  inZone,
} from "../src/lib/activity";

const mission = { intent: "thriller", diversify_languages: false, limit: 5 };
const settings = {
  enabled: true,
  paused: false,
  frequency: "weekly",
  weekday: 0,
  local_time: "19:00",
  timezone: "Asia/Kolkata",
  mission,
};
const valid = { revision: 0, settings };
it("accepts a Monday at revision zero and rejects inconsistent schedules", () => {
  expect(update.parse(valid)).toEqual(valid);
  for (const change of [
    { frequency: "daily" },
    { weekday: null },
    { weekday: 7 },
    { local_time: "24:00" },
    { enabled: false, paused: true },
    { timezone: "../bad" },
    { mission: { ...mission, id: crypto.randomUUID() } },
    { mission: { ...mission, routing: { use_model: true } } },
  ]) {
    expect(
      update.safeParse({ ...valid, settings: { ...settings, ...change } })
        .success,
    ).toBe(false);
  }
  expect(update.safeParse({ ...valid, revision: -1 }).success).toBe(false);
});
it("preserves default thriller semantics and refuses to drop custom template features", () => {
  const raw = {
    ...mission,
    agents: null,
    context: null,
    observations: [],
    routing: null,
  };
  expect(editableTemplate(raw)).toEqual(mission);
  expect(agentsOf(editableTemplate(raw)!)).toEqual(["thriller"]);
  for (const change of [
    { observations: [{ tmdb_id: 2 }] },
    { context: {} },
    { routing: { use_model: true } },
    { futureField: false },
  ]) {
    expect(editableTemplate({ ...raw, ...change })).toBeNull();
  }
  expect(inZone("2026-12-21T13:30:00Z", "Unsupported/Test")).toBe(
    "2026-12-21T13:30:00.000Z",
  );
});
it("rejects duplicated, invented and impossible report filters", () => {
  for (const q of [
    "day=2026-02-29",
    "day=0001-01-01",
    "day=2026-12-21&day=2026-12-21",
    "tz=UTC",
  ])
    expect(activityParams(new URLSearchParams(q), false)).toBeNull();
  for (const q of [
    "offset=-1",
    "status=all",
    "scheduled=1",
    "limit=101",
    "status=running&status=running",
  ])
    expect(activityParams(new URLSearchParams(q), true)).toBeNull();
});
it("only forwards allowed activity paths and bodyless, same-origin cancellation", async () => {
  const host = "localhost:3000",
    local = "http://" + host;
  const key = crypto.randomUUID();
  const spy = vi
    .spyOn(globalThis, "fetch")
    .mockImplementation(async () => Response.json({}));
  async function call(
    method: string,
    path: string,
    body?: object,
    origin = local,
  ) {
    const send = method === "GET" ? GET : method === "PUT" ? PUT : POST;
    const response = await send(
      new Request(local + "/api/" + path, {
        method,
        headers: { host, origin, "content-type": "application/json" },
        body: JSON.stringify(body),
      }),
      { params: Promise.resolve({ path: path.split("?")[0].split("/") }) },
    );
    return response.status;
  }
  try {
    expect(await call("GET", "activity/daily?day=2024-02-29")).toBe(200);
    expect(await call("GET", "missions?scheduled=false&offset=8&limit=9")).toBe(
      200,
    );
    expect(await call("GET", "autonomy")).toBe(200);
    expect(await call("PUT", "autonomy", valid)).toBe(200);
    expect(await call("POST", "missions/" + key + "/cancel")).toBe(200);
    expect(String(spy.mock.calls[0][0])).toContain("day=2024-02-29");
    expect(String(spy.mock.calls[1][0])).toContain("scheduled=false");
    expect(spy.mock.calls[4][1]?.body).toBeUndefined();
    expect(await call("PUT", "autonomy", { ...valid, extra: true })).toBe(422);
    expect(await call("GET", "missions?limit=1&limit=2")).toBe(422);
    expect(await call("POST", "missions/" + key + "/cancel", {})).toBe(422);
    expect(
      await call(
        "POST",
        "missions/" + key + "/cancel",
        undefined,
        "https://elsewhere.invalid",
      ),
    ).toBe(403);
    expect(await call("POST", "missions/" + key + "/resume")).toBe(404);
    expect(await call("POST", "missions/wrong/cancel")).toBe(404);
    expect(spy).toHaveBeenCalledTimes(5);
  } finally {
    spy.mockRestore();
  }
});
