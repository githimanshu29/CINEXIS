import { it, expect, vi } from "vitest";
import { first, fixture, emptyPreference } from "./taste-fixture";
import { profile, firstDimension, groupEvidence } from "../src/lib/taste";
import { PATCH, DELETE } from "../src/app/api/[...path]/route";

it("groups repeat answers by viewing while keeping two watches of the same film separate", () => {
  const p = profile.parse(fixture());
  expect(firstDimension(p)).toBe("pacing");
  expect(
    groupEvidence(p.preferences.pacing).map(([, entries]) => entries.length),
  ).toEqual([2, 1]);
  p.preferences.pacing = emptyPreference("pacing");
  expect(firstDimension(p)).toBe("ending_ambiguity");
});
it("rejects missing sources, overstated counts and invalid levels", () => {
  const data = fixture();
  data.preferences.pacing.evidence_count = 3;
  expect(profile.safeParse(data).success).toBe(false);
  data.preferences.pacing.evidence_count = 2;
  delete data.sources[first];
  expect(profile.safeParse(data).success).toBe(false);
  const other = fixture();
  other.preferences.ending_ambiguity.preferred = "slow";
  expect(profile.safeParse(other).success).toBe(false);
});
it("allows only versioned, same-origin writes for an individual dimension", async () => {
  const host = "127.0.0.1:3000",
    local = "http://" + host;
  const spy = vi
    .spyOn(globalThis, "fetch")
    .mockImplementation(async () => Response.json({}));
  async function send(
    method: string,
    query: string,
    body?: object,
    dim = "pacing",
    origin = local,
  ) {
    const path = ["preferences", dim];
    const r = await (method === "PATCH" ? PATCH : DELETE)(
      new Request(local + "/api/" + path.join("/") + "?" + query, {
        method,
        headers: { host, origin, "content-type": "application/json" },
        body: JSON.stringify(body),
      }),
      { params: Promise.resolve({ path }) },
    );
    return r.status;
  }
  try {
    const v = "expected_version=0";
    expect(await send("PATCH", v, { choice: "steady" })).toBe(200);
    expect(await send("PATCH", v, { choice: null })).toBe(200);
    expect(await send("DELETE", v)).toBe(200);
    expect(String(spy.mock.calls[0][0])).toContain(
      "/preferences/pacing?expected_version=0",
    );
    expect(spy.mock.calls[1][1]?.body).toBe('{"choice":null}');
    expect(spy.mock.calls[2][1]?.method).toBe("DELETE");
    for (const bad of [
      "",
      v + "&" + v,
      "expected_version=-1",
      "expected_version=9007199254740992",
    ])
      expect(await send("DELETE", bad)).toBe(404);
    for (const choice of ["depends", "intense", false, []])
      expect(await send("PATCH", v, { choice })).toBe(422);
    expect(await send("PATCH", v, { choice: "fast", title: "x" })).toBe(422);
    expect(await send("DELETE", v, undefined, "unknown")).toBe(404);
    expect(await send("DELETE", v, {})).toBe(422);
    expect(
      await send("DELETE", v, undefined, "pacing", "https://other.example"),
    ).toBe(403);
    expect(spy).toHaveBeenCalledTimes(3);
  } finally {
    spy.mockRestore();
  }
});
