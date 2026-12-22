import { expect, it, vi } from "vitest";
import {
  answer,
  changes,
  chooseOption,
  type Question,
  type Summary,
} from "../src/lib/check-in";
import { PUT, DELETE } from "../src/app/api/[...path]/route";

it("keeps uncertainty, an exclusive option and an empty draft distinct", () => {
  const q: Question = {
    id: "liked",
    prompt: "What worked?",
    multiple: true,
    options: ["pacing", "ending", "nothing"],
    ask_impact: false,
    accepts_scene: false,
  };
  expect(chooseOption(q, ["pacing", "ending"], "nothing")).toEqual(["nothing"]);
  expect(chooseOption(q, ["nothing"], "pacing")).toEqual(["pacing"]);
  expect(chooseOption(q, ["pacing"], "pacing")).toEqual([]);
  expect(chooseOption(q, ["ending"], "fake")).toEqual(["ending"]);
  for (const choices of [
    [],
    ["pacing", "pacing"],
    ["nothing", "ending"],
    ["skip", "tired"],
    ["none", "distracted"],
  ])
    expect(answer.safeParse({ choices }).success).toBe(false);
});
it("preserves minute zero, trims private cues and rejects impossible inputs", () => {
  const a = { choices: ["confused"], impact: "helped" };
  expect(answer.parse({ ...a, minute: 0, scene_cue: "  A bridge  " })).toEqual({
    ...a,
    minute: 0,
    scene_cue: "A bridge",
  });
  for (const field of [
    { minute: true },
    { minute: -1 },
    { minute: 1001 },
    { minute: 1.4 },
    { scene_cue: " " },
    { scene_cue: "x".repeat(181) },
    { scene_cue: "\0" },
    { prediction: 5 },
  ])
    expect(answer.safeParse({ ...a, ...field }).success).toBe(false);
});
it("counts evidence changes under an unchanged preference without equating silence to dislike", () => {
  const p: Summary = {
    preferred: "slow",
    status: "explicit",
    has_contradiction: false,
    evidence_count: 1,
    supporting_views: 1,
    opposing_views: 0,
  };
  expect(changes({ pacing: p }, { pacing: { ...p } })).toEqual([]);
  expect(
    changes({ pacing: p }, { pacing: { ...p, has_contradiction: true } }),
  ).toEqual(["pacing"]);
  expect(
    changes({ pacing: p }, { pacing: { ...p, supporting_views: 0 } }),
  ).toEqual(["pacing"]);
});
it("limits corrections and removal to a single same-origin versioned answer", async () => {
  const host = "127.0.0.1:3000",
    origin = "http://" + host;
  const spy = vi
    .spyOn(globalThis, "fetch")
    .mockImplementation(async () => Response.json({}));
  const id = crypto.randomUUID();
  const send = async (
    method: "DELETE" | "PUT",
    query: string,
    body?: object,
    source = origin,
    path = ["viewings", id, "answers", "moment"],
  ) => {
    const r = await (method === "DELETE" ? DELETE : PUT)(
      new Request(origin + "/api/" + path.join("/") + "?" + query, {
        method,
        headers: { host, origin: source, "content-type": "application/json" },
        body: JSON.stringify(body),
      }),
      { params: Promise.resolve({ path }) },
    );
    return r.status;
  };
  try {
    const v = "expected_version=0";
    expect(
      await send("PUT", v, {
        choices: ["curious"],
        minute: 0,
        scene_cue: "train",
      }),
    ).toBe(200);
    expect(await send("DELETE", v)).toBe(200);
    expect(spy.mock.calls[1][1]?.method).toBe("DELETE");
    expect(spy.mock.calls[1][1]?.body).toBeUndefined();
    expect(String(spy.mock.calls[1][0])).toContain(
      "answers/moment?expected_version=0",
    );
    for (const query of [
      "",
      v + "&" + v,
      "expected_version=-1",
      v + "&all=true",
      "expected_version=9007199254740992",
    ])
      expect(await send("DELETE", query)).toBe(404);
    expect(await send("DELETE", v, {})).toBe(422);
    expect(await send("DELETE", v, undefined, "https://outside.example")).toBe(
      403,
    );
    expect(await send("DELETE", v, undefined, origin, ["viewings", id])).toBe(
      404,
    );
    expect(spy).toHaveBeenCalledTimes(2);
  } finally {
    spy.mockRestore();
  }
});
