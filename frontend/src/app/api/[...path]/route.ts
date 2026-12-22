import { listParams, log, patch, reviewSchema } from "../../../lib/library";
import { z } from "zod";
import { filters, replacement, eventSchema } from "../../../lib/discovery";
const id = z.string().uuid();
const answer = z
  .object({
    choices: z
      .array(z.string().regex(/^[a-z_]+$/))
      .min(1)
      .max(15),
    impact: z.enum(["helped", "hurt", "mixed", "unsure"]).optional(),
  })
  .strict();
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
    if (group === "movies" && key === "search" && path.length === 2) {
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
      (path.length === 1 && ["profile", "missions"].includes(group)) ||
      (path.length === 2 &&
        ((group === "missions" && key === "discover") ||
          (group === "movies" && /^\d+$/.test(key)) ||
          (uuid && ["missions", "viewings"].includes(group))))
    ))
      return fail(404);
  } else {
    const version = url.searchParams.get("expected_version");
    const saving =
      request.method === "PUT" &&
      group === "viewings" &&
      uuid &&
      kind === "answers" &&
      path.length === 4 &&
      /^[a-z_]+$/.test(name) &&
      version &&
      /^\d+$/.test(version);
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
    const schema = editing
      ? patch
      : action
        ? kind === "events"
          ? eventSchema
          : kind === "replacement"
            ? replacement
            : null
        : saving
          ? answer
          : request.method === "POST" && path.length === 1
            ? group === "missions"
              ? filters
              : group === "viewings"
                ? log
                : null
            : null;
    if (!schema) return fail(404);
    if (saving) target.searchParams.set("expected_version", version);
    const data = schema.safeParse(await request.json().catch(() => null));
    if (!data.success) return fail(422);
    body = JSON.stringify(data.data);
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
export { handle as GET, handle as POST, handle as PATCH, handle as PUT };
