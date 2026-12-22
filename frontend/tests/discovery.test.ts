import { expect, it, vi } from "vitest";
import {
  filters,
  feedStatus,
  eventSchema,
  countReasons,
} from "../src/lib/discovery";
import { POST, GET } from "../src/app/api/[...path]/route";

const id = crypto.randomUUID();
const minimal = { id, intent: "filters", diversify_languages: false };
it("rejects contradictory or unsafe filters instead of broadening them", () => {
  for (const extras of [
    { agents: ["thriller"] },
    { sci_fi_focus: "spectacle" },
    { intent: "specialists", agents: ["thriller", "thriller"] },
    { intent: "investigation", agents: ["hidden_gems"] },
    { year_from: 2020, year_to: 2018 },
    { exclude: [0] },
    { exclude: [2147483648] },
    { limit: 6 },
    { origin_country: "in" },
    { signals_region: "UKR" },
    {
      context: {
        preferences: { pacing: "chaotic" },
        expires_at: new Date().toISOString(),
      },
    },
    { routing: { use_model: true } },
    { observations: [{ tmdb_id: 42 }] },
  ])
    expect(filters.safeParse({ ...minimal, ...extras }).success).toBe(false);
  expect(
    filters.parse({
      ...minimal,
      limit: 1,
      origin_country: "KR",
      signals_region: "IN",
    }),
  ).toMatchObject(minimal);
});
it("expires feeds at exactly a day and refuses future claims", () => {
  const feed = {
    status: "available",
    feed: "trending",
    matches: [1],
    region: null,
    retrieved_at: "2026-12-21T00:00:00Z",
  } as const;
  const signal = { ...feed, matches: [1] };
  const t = Date.parse(signal.retrieved_at);
  expect(
    [t - 1, t, t + 86399999, t + 86400000].map((now) =>
      feedStatus(signal, now),
    ),
  ).toEqual(["stale", "available", "available", "stale"]);
  expect(countReasons({ 1: "year", 2: "year", 3: "already_logged" })).toBe(
    "2 year · 1 already logged",
  );
});
it("restricts display and dismissal payloads", () => {
  for (const bad of [
    { kind: "shown", position: 0 },
    { kind: "shown", reason: "unavailable", position: 2 },
    { kind: "dismissed" },
    { kind: "dismissed", reason: "unavailable", position: 1 },
    { kind: "ignored" },
  ])
    expect(eventSchema.safeParse({ tmdb_id: 31, ...bad }).success).toBe(false);
});
it("allows only the shelf read, typed swap and event writes through the new paths", async () => {
  const headers = {
    host: "localhost:3000",
    origin: "http://localhost:3000",
    "content-type": "application/json",
  };
  const spy = vi
    .spyOn(globalThis, "fetch")
    .mockImplementation(async () => Response.json({ ok: true }));
  try {
    const send = (path: string[], body?: object) =>
      (body ? POST : GET)(
        new Request(headers.origin + "/api/" + path.join("/"), {
          headers,
          method: body ? "POST" : "GET",
          body: JSON.stringify(body),
        }),
        { params: Promise.resolve({ path }) },
      );
    expect((await send(["missions", "discover"])).ok).toBe(true);
    expect(
      (
        await send(["missions", id, "replacement"], {
          id: crypto.randomUUID(),
          replace_tmdb_id: 31,
        })
      ).ok,
    ).toBe(true);
    expect(
      (
        await send(["missions", id, "events"], {
          kind: "shown",
          tmdb_id: 31,
          position: 1,
        })
      ).ok,
    ).toBe(true);
    expect(
      (
        await send(["missions", id, "events"], {
          kind: "dismissed",
          tmdb_id: 31,
        })
      ).status,
    ).toBe(422);
    expect((await send(["missions", id, "cancel"], {})).status).toBe(404);
    expect(spy).toHaveBeenCalledTimes(3);
  } finally {
    spy.mockRestore();
  }
});
