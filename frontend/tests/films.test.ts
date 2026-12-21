import { expect, it } from "vitest";
import { catalogue, duration, imageUrl, localSearch } from "../src/lib/films";
import { mission, viewing } from "../src/lib/api";
import { existsSync } from "node:fs";
import { POST, GET } from "../src/app/api/[...path]/route";

it("keeps editions distinct and has every local asset", () => {
  expect(new Set(catalogue.map((f) => f.tmdb_id)).size).toBe(catalogue.length);
  for (const f of catalogue)
    for (const src of [f.poster_url, f.backdrop_url])
      if (src) expect(existsSync("public" + imageUrl(src))).toBe(true);
  expect(localSearch("  DUNE ").map((f) => f.release_year)).toEqual([
    2024, 2021,
  ]);
  expect(localSearch(".*")).toEqual([]);
});
it("does not invent missing minutes", () => {
  expect([null, 59, 60, 166].map(duration)).toEqual([
    null,
    "59m",
    "1h",
    "2h 46m",
  ]);
});
it("allows only the artwork sources we use", () => {
  for (const src of [
    "javascript:alert(1)",
    "//x",
    "https://image.tmdb.org.evil/t/p/w500/poster.jpg",
    "/film/../secret",
    "/movies/placeholder.svg",
  ])
    expect(imageUrl(src)).toBeUndefined();
  expect(imageUrl("https://image.tmdb.org/t/p/w500/p.jpg")).toBeTruthy();
});
it("rejects malformed responses", () => {
  expect(mission.safeParse({ results: [{}] }).success).toBe(false);
  expect(viewing.safeParse({ status: "finished" }).success).toBe(false);
});
const context = (path: string[]) => ({ params: Promise.resolve({ path }) });
const host = "127.0.0.1:3000";
const write = (origin: string) =>
  POST(
    new Request("http://" + host + "/api/missions", {
      method: "POST",
      headers: { host, origin, "content-type": "application/json" },
      body: JSON.stringify({
        id: crypto.randomUUID(),
        agents: ["thriller"],
        diversify_languages: false,
        routing: { use_model: true },
      }),
    }),
    context(["missions"]),
  );
it("blocks foreign writes and unrequested model routes", async () => {
  expect((await write("https://elsewhere.test")).status).toBe(403);
  expect((await write("http://" + host)).status).toBe(422);
  expect(
    (
      await GET(
        new Request("http://" + host + "/api/docs", { headers: { host } }),
        context(["docs"]),
      )
    ).status,
  ).toBe(404);
});
