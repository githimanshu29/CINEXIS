import { activityParams, update } from "../../../lib/activity";
import { correctionFor, dimension } from "../../../lib/taste";
import { answer } from "../../../lib/check-in";
import { listParams, log, patch, reviewSchema } from "../../../lib/library";
import { z } from "zod";
import { filters, replacement, eventSchema } from "../../../lib/discovery";
const id = z.string().uuid();
const fail = (status: number) =>
  Response.json({ error: "Request unavailable" }, { status });
async function handle(
  request: Request,
  context: { params: Promise<{ path: string[] }> },
) {
  const url = new URL(request.url);
  const host = request.headers.get("host");
  if (!host || !/^(localhost|127\.0\.0\.1)(:\d+)?$/.test(host))
    return fail(403);
  if (
    request.method !== "GET" &&
    (request.headers.get("origin") !== "http://" + host ||
      request.headers.get("content-type") !== "application/json")
  )
    return fail(403);
  const { path } = await context.params;
  const [group, key, kind, name] = path;
  const target = new URL(
    process.env.CINEXIS_API_URL ?? "http://127.0.0.1:8000",
  );
  const uuid = id.safeParse(key).success;
  let body: string | undefined;
  if (request.method === "GET") {
    if (
      (group === "missions" && path.length === 1) ||
      (group === "activity" && key === "daily" && path.length === 2)
    ) {
      const params = activityParams(url.searchParams, group === "missions");
      if (params === null) return fail(422);
      target.search = params;
    } else if (group === "movies" && key === "search" && path.length === 2) {
      const q = url.searchParams.get("query")?.trim();
      if (!q || q.length > 200) return fail(422);
      target.searchParams.set("query", q);
      const year = url.searchParams.get("year");
      if (year !== null) {
        if (!/^\d{4}$/.test(year) || Number(year) < 1880 || Number(year) > 2100)
          return fail(422);
        target.searchParams.set("year", year);
      }
    } else if (
      (group === "viewings" && path.length === 1) ||
      (group === "missions" && key === "saved" && path.length === 2)
    ) {
      const params = listParams(url.searchParams, group === "viewings");
      if (params === null) return fail(422);
      target.search = params;
    } else if (!(
      (path.length === 1 &&
        (group === "profile" || (group === "autonomy" && !url.search))) ||
      (path.length === 2 &&
        ((group === "missions" && key === "discover") ||
          (group === "movies" && /^\d+$/.test(key)) ||
          (uuid && ["missions", "viewings"].includes(group))))
    ))
      return fail(404);
  } else {
    const version = url.searchParams.get("expected_version");
    const versioned =
      url.searchParams.size === 1 &&
      version !== null &&
      /^\d+$/.test(version) &&
      Number.isSafeInteger(Number(version));
    const dim = dimension.safeParse(key);
    const preference =
      versioned &&
      path.length === 2 &&
      group === "preferences" &&
      dim.success &&
      (request.method === "PATCH" || request.method === "DELETE")
        ? correctionFor(dim.data)
        : null;
    const changingAnswer =
      (request.method === "PUT" || request.method === "DELETE") &&
      group === "viewings" &&
      uuid &&
      kind === "answers" &&
      path.length === 4 &&
      /^[a-z_]{1,32}$/.test(name) &&
      versioned;
    const action =
      request.method === "POST" &&
      path.length === 3 &&
      group === "missions" &&
      uuid;
    const editing =
      request.method === "PATCH" &&
      group === "viewings" &&
      uuid &&
      path.length === 2;
    const cancel = action && kind === "cancel" && !url.search;
    const schedule =
      group === "autonomy" &&
      path.length === 1 &&
      request.method === "PUT" &&
      !url.search;
    function writeSchema() {
      if (schedule) return update;
      if (preference) return preference;
      if (editing) return patch;
      if (action && kind === "events") return eventSchema;
      if (action && kind === "replacement") return replacement;
      if (changingAnswer) return answer;
      if (request.method === "POST" && path.length === 1) {
        if (group === "missions") return filters;
        if (group === "viewings") return log;
      }
      return null;
    }
    const schema = writeSchema();
    if (!schema && !cancel) return fail(404);
    if (versioned && (changingAnswer || preference))
      target.searchParams.set("expected_version", version);
    if (request.method === "DELETE" || cancel) {
      if (request.body !== null && (await request.text()).length > 0)
        return fail(422);
    } else if (schema) {
      const data = schema.safeParse(await request.json().catch(() => null));
      if (!data.success) return fail(422);
      body = JSON.stringify(data.data);
    }
  }
  target.pathname = "/" + path.join("/");
  try {
    const res = await fetch(target, {
      method: request.method,
      headers: body ? { "content-type": "application/json" } : undefined,
      body,
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(95000),
    });
    if (request.method === "PATCH" && res.status === 409) {
      const parsed = reviewSchema.safeParse(await res.json().catch(() => null));
      if (parsed.success)
        return Response.json(parsed.data, {
          status: 409,
          headers: { "Cache-Control": "private, no-store" },
        });
    }
    if (!res.ok) return fail(res.status);
    return Response.json(await res.json(), {
      headers: { "Cache-Control": "private, no-store" },
    });
  } catch (error) {
    return fail(
      error instanceof Error && error.name === "TimeoutError" ? 504 : 503,
    );
  }
}
export {
  handle as GET,
  handle as POST,
  handle as DELETE,
  handle as PATCH,
  handle as PUT,
};
