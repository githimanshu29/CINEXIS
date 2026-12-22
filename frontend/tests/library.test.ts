import { it, expect, vi } from "vitest";
import { GET, PATCH, POST } from "../src/app/api/[...path]/route";
import {
  log,
  patch,
  watchTime,
  localMinute,
  correction,
  type Entry,
} from "../src/lib/library";
const id = crypto.randomUUID();
it("prevents ambiguous identities, silent discard and fake ratings", () => {
  const base = { status: "finished", id };
  for (const bad of [
    {},
    { title: " " },
    { title: "x", tmdb_id: 12 },
    { title: "a\0b" },
    { tmdb_id: 0 },
    { title: "x", rating: 7.25 },
    { title: "x", watched_at: "2026-12-22" },
  ])
    expect(log.safeParse({ ...base, ...bad }).success).toBe(false);
  expect(log.parse({ ...base, title: "  100%_film  " }).title).toBe(
    "100%_film",
  );
  for (const bad of [
    {},
    { revision: 0, rating: 4 },
    { status: null },
    { discard_incompatible_at_version: 1 },
    { rating: 0 },
    { title: "new identity" },
  ])
    expect(patch.safeParse({ revision: 1, ...bad }).success).toBe(false);
});
it("round-trips local dates and preserves seconds on rating-only corrections", () => {
  const v: Entry = {
    id,
    title: "Echo",
    tmdb_id: null,
    status: "watching",
    rating: 5,
    check_in_dismissed: false,
    revision: 4,
    recorded_at: "2026-12-01T00:00:00Z",
    watched_at: "2026-11-28T23:59:41.500Z",
  };
  const time = localMinute(v.watched_at);
  expect(correction(v, { time, status: "watching", rating: null })).toEqual({
    revision: 4,
    rating: null,
  });
  expect(correction(v, { time: "", status: "finished", rating: 5 })).toEqual({
    revision: 4,
    watched_at: null,
    status: "finished",
  });
  expect(localMinute(watchTime("2024-02-29T12:01"))).toBe("2024-02-29T12:01");
  expect(() => watchTime("2023-02-29T12:01")).toThrow();
});
it("forwards typed history, saved pages, year and safe PATCH only", async () => {
  const host = "127.0.0.1:3000",
    origin = "http://" + host;
  const spy = vi
    .spyOn(globalThis, "fetch")
    .mockImplementation(async () => Response.json({}));
  async function send(path: string, body?: object, method = "PATCH") {
    const handler = body ? (method === "PATCH" ? PATCH : POST) : GET;
    const response = await handler(
      new Request(origin + "/api/" + path, {
        headers: { host, origin, "content-type": "application/json" },
        method: body ? method : "GET",
        body: JSON.stringify(body),
      }),
      { params: Promise.resolve({ path: path.split("?")[0].split("/") }) },
    );
    return response.status;
  }
  try {
    expect(
      await send(
        "viewings?status=stopped&limit=13&offset=12&title=100%25_Film",
      ),
    ).toBe(200);
    expect(
      new URL(String(spy.mock.calls[0][0])).searchParams.get("title"),
    ).toBe("100%_Film");
    expect(await send("movies/search?query=Echo&year=2009")).toBe(200);
    expect(String(spy.mock.calls[1][0])).toContain("year=2009");
    expect(await send("missions/saved?offset=12&limit=13")).toBe(200);
    expect(await send("viewings/" + id, { revision: 1, rating: null })).toBe(
      200,
    );
    expect(spy.mock.calls[3][1]?.method).toBe("PATCH");
    expect(
      await send(
        "missions/" + id + "/events",
        { tmdb_id: 4, kind: "saved" },
        "POST",
      ),
    ).toBe(200);
    for (const path of [
      "missions/saved?status=finished",
      "viewings?limit=101",
      "viewings?offset=-1",
      "viewings?status=finished&status=watching",
      "movies/search?query=x&year=0",
    ])
      expect(await send(path)).toBe(422);
    expect(
      await send("viewings/" + id, {
        revision: 1,
        status: "finished",
        discard_incompatible_at_version: 7,
      }),
    ).toBe(422);
    expect(
      await send("missions/" + id, { revision: 1, status: "finished" }),
    ).toBe(404);
    expect(spy).toHaveBeenCalledTimes(5);
  } finally {
    spy.mockRestore();
  }
});

it("only translates a reviewed version alongside an explicit status change", () => {
  expect(
    patch.safeParse({ revision: 1, confirmed_removal_at_version: 2, rating: 5 })
      .success,
  ).toBe(false);
  expect(
    patch.parse({
      revision: 1,
      status: "finished",
      confirmed_removal_at_version: 2,
    }),
  ).toEqual({
    revision: 1,
    status: "finished",
    discard_incompatible_at_version: 2,
  });
});
