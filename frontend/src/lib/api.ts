import { z } from "zod";
import { filmSchema } from "./films";
export const search = z.object({ results: z.array(filmSchema) });
export const card = filmSchema
  .extend({
    year: z.number().nullable(),
    runtime: z.number().nullable(),
    language: z.string().nullable(),
  })
  .transform((c) => ({
    ...c,
    release_year: c.year,
    runtime_minutes: c.runtime,
    original_language: c.language,
  }));
export const mission = z.object({
  id: z.string(),
  status: z.string(),
  reason: z.string().nullable(),
  results: z.array(card),
  selected_agents: z.array(z.string()),
  trace: z.array(
    z.object({ node: z.string(), action: z.string(), elapsed_ms: z.number() }),
  ),
});
export const runs = z.array(
  z.object({
    id: z.string(),
    created_at: z.string(),
    status: z.string(),
    result_count: z.number(),
    catalogue_calls: z.number(),
    selected_agents: z.array(z.string()),
    scheduled_for: z.string().nullable(),
  }),
);
export const profile = z.object({
  preferences: z.record(
    z.string(),
    z.object({
      preferred: z.string().nullable(),
      status: z.string(),
      evidence_count: z.number(),
      evidence: z.array(
        z.object({ reason: z.string(), question_id: z.string() }),
      ),
    }),
  ),
});
const entry = z.object({
  id: z.string(),
  title: z.string(),
  status: z.string(),
  rating: z.number().nullable(),
});
export const historySchema = z.array(entry);
export const viewing = entry.extend({
  profile_version: z.number(),
  suggested_question_id: z.string().nullable(),
  remaining_questions: z.array(
    z.object({
      id: z.string(),
      prompt: z.string(),
      options: z.array(z.string()),
      multiple: z.boolean(),
      ask_impact: z.boolean(),
    }),
  ),
  learning: z.array(z.object({ dimension: z.string(), reason: z.string() })),
});
export type Viewing = z.infer<typeof viewing>;
export type Mission = z.infer<typeof mission>;
export async function api<T>(
  path: string,
  schema: z.ZodType<T>,
  method = "GET",
  body?: unknown,
): Promise<T> {
  const res = await fetch("/api/" + path, {
    method,
    cache: "no-store",
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: JSON.stringify(body),
  }).catch(() => {
    throw Error("Connection lost. Check your network and retry.");
  });
  if (!res.ok)
    throw Error(
      (
        {
          409: "This record changed. Reopen it from your library.",
          422: "Check your choices and try again.",
          429: "Catalogue limit reached. Try again later.",
          504: "The request timed out. Please retry.",
          404: "This item is no longer available.",
        } as Record<number, string>
      )[res.status] ??
        "Cinema service unavailable. Check the local backend and try again.",
    );
  const parsed = schema.safeParse(await res.json());
  if (!parsed.success)
    throw Error("Unexpected cinema data. Check the backend version.");
  return parsed.data;
}
