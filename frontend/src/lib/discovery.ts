import { z } from "zod";
import { filmSchema, human } from "./films";

export const levels = {
  psychological_tension: ["gentle", "moderate", "intense"],
  narrative_complexity: ["straightforward", "layered", "complex"],
  pacing: ["slow", "steady", "fast"],
  emotional_intensity: ["restrained", "moderate", "intense"],
  ending_ambiguity: ["resolved", "partly_open", "open"],
} as const;
export const agentNames = {
  thriller: "Thriller",
  sci_fi: "Sci-Fi",
  hidden_gems: "Hidden gems",
};
export const focuses = [
  "speculation",
  "relationships",
  "world_building",
  "spectacle",
] as const;
export const reasons = {
  wrong_mood: "Wrong mood",
  unavailable: "Unavailable",
  already_seen: "Already seen",
  never_show_again: "Never recommend again",
};
export type Reason = keyof typeof reasons;
const preference = z
  .strictObject({
    psychological_tension: z.enum(levels.psychological_tension).optional(),
    narrative_complexity: z.enum(levels.narrative_complexity).optional(),
    pacing: z.enum(levels.pacing).optional(),
    emotional_intensity: z.enum(levels.emotional_intensity).optional(),
    ending_ambiguity: z.enum(levels.ending_ambiguity).optional(),
  })
  .refine((v) => Object.keys(v).length > 0);
const id = z.string().uuid();
const movieId = z.number().int().positive().max(2147483647);
const year = z.number().int().min(1880).max(2200);
const country = z.string().regex(/^[A-Z]{2}$/);
export const criteria = z
  .strictObject({
    intent: z
      .enum(["filters", "specialists", "investigation", "thriller"])
      .optional(),
    agents: z
      .array(z.enum(["thriller", "sci_fi", "hidden_gems"]))
      .min(1)
      .max(3)
      .optional(),
    sci_fi_focus: z.enum(focuses).optional(),
    max_runtime: z.number().int().positive().max(1000).optional(),
    diversify_languages: z.boolean(),
    limit: z.number().int().min(1).max(5).optional(),
    year_from: year.optional(),
    year_to: year.optional(),
    original_language: z
      .string()
      .regex(/^[a-z]{2}$/)
      .optional(),
    origin_country: country.optional(),
    signals_region: country.optional(),
    exclude: z.array(movieId).max(500).optional(),
  })
  .refine((v) => !v.year_from || !v.year_to || v.year_from <= v.year_to, {
    message: "Start year must be before or equal to end year.",
  })
  .refine((v) =>
    v.intent === "filters"
      ? !v.agents
      : v.agents
        ? new Set(v.agents).size === v.agents.length
        : v.intent === "thriller" || v.intent === "investigation",
  )
  .refine((v) => !v.sci_fi_focus || v.agents?.includes("sci_fi"))
  .refine(
    (v) =>
      (v.intent !== "investigation" && v.intent !== "thriller") ||
      !v.agents ||
      v.agents.includes("thriller"),
  );
export const filters = criteria.safeExtend({
  id,
  context: z
    .strictObject({ preferences: preference, expires_at: z.iso.datetime() })
    .optional(),
});
export const replacement = z.strictObject({ id, replace_tmdb_id: movieId });
export const eventSchema = z.discriminatedUnion("kind", [
  z.strictObject({ kind: z.literal("saved"), tmdb_id: movieId }),
  z.strictObject({
    kind: z.literal("shown"),
    tmdb_id: movieId,
    position: z.number().int().min(1).max(5),
  }),
  z.strictObject({
    kind: z.literal("dismissed"),
    tmdb_id: movieId,
    reason: z.enum([
      "wrong_mood",
      "unavailable",
      "already_seen",
      "never_show_again",
    ]),
  }),
]);
export const receipt = z.object({
  mission_id: id,
  tmdb_id: movieId,
  kind: z.enum(["shown", "dismissed", "saved"]),
});
const signal = z.object({
  feed: z.enum(["trending", "now_playing"]),
  region: z.string().nullable(),
  retrieved_at: z.string().nullable(),
  status: z.enum(["available", "unavailable", "stale"]),
  matches: z.array(movieId),
});
export type Signal = z.infer<typeof signal>;
const breakdown = z.object({
  dimension: z.string(),
  preference_status: z.string(),
  weight: z.number(),
  compatibility: z.number(),
  has_contradiction: z.boolean(),
});
const rawCard = filmSchema.extend({
  year: z.number().nullable(),
  runtime: z.number().nullable(),
  language: z.string().nullable(),
  fit: z.number().nullable().optional(),
  contributors: z.record(z.string(), z.array(z.string())).default({}),
  contributions: z.array(breakdown).default([]),
  skipped: z.record(z.string(), z.string()).default({}),
  unknown: z.array(z.string()).default([]),
  recognition: z
    .object({
      votes: z.number(),
      median_votes: z.number(),
      pool_size: z.number(),
    })
    .nullish(),
  sci_fi_signals: z.record(z.string(), z.array(z.string())).default({}),
});
function normalize<T extends z.infer<typeof rawCard>>(c: T) {
  return {
    ...c,
    release_year: c.year,
    runtime_minutes: c.runtime,
    original_language: c.language,
  };
}
export const card = rawCard.transform(normalize);
export type Card = z.infer<typeof card>;
const pick = rawCard
  .extend({
    mission_id: id,
    shown: z.boolean(),
    saved: z.boolean().default(false),
    position: z.number().int().min(1).max(5),
    signals: z.array(signal),
  })
  .transform(normalize);
export type PickCard = z.infer<typeof pick>;
export const summary = z.object({
  id,
  completed_at: z.string().nullish(),
  selected_agents: z.array(z.string()),
  context_status: z.string().nullish(),
  rejected: z.record(z.string(), z.string()).default({}),
  signals: z.array(signal).default([]),
});
const shelf = summary.extend({
  limit: z.number().int().min(1).max(5),
  hidden_count: z.number(),
  results: z.array(pick),
});
export type Shelf = z.infer<typeof shelf>;
export const discovery = z.object({
  manual: shelf.nullable(),
  scheduled: shelf.nullable(),
});
export type Home = z.infer<typeof discovery>;
export const mission = summary.extend({
  status: z.string(),
  reason: z.string().nullable(),
  results: z.array(card),
  trace: z.array(
    z.object({
      node: z.string(),
      action: z.string(),
      elapsed_ms: z.number(),
      tmdb_id: z.number().nullish(),
    }),
  ),
});

// The initial POST returns the historical publication. Fresh cards have no receipt yet.
export function published(run: z.infer<typeof mission>, limit: number): Shelf {
  return {
    ...run,
    limit,
    hidden_count: 0,
    results: run.results.map((c, i) => ({
      ...c,
      position: i + 1,
      mission_id: run.id,
      shown: false,
      saved: false,
      signals: run.signals.filter((s) => s.matches.includes(c.tmdb_id)),
    })),
  };
}
export function agentName(name: string) {
  return Object.hasOwn(agentNames, name)
    ? agentNames[name as keyof typeof agentNames]
    : human(name);
}
export function feedStatus(s: Signal, now: number) {
  const age = now - Date.parse(s.retrieved_at ?? "");
  return s.status === "available" && !(age >= 0 && age < 86400000)
    ? "stale"
    : s.status;
}
export function countReasons(rejected: Record<string, string>) {
  const counts = new Map<string, number>();
  for (const reason of Object.values(rejected))
    counts.set(reason, (counts.get(reason) ?? 0) + 1);
  return [...counts]
    .sort((a, b) => b[1] - a[1])
    .map(([r, n]) => n + " " + human(r).toLowerCase())
    .join(" · ");
}
export function fitLabel(c: Card) {
  return (
    (
      {
        matches_known: "Matches known tastes",
        mixed: "Mixed fit",
        opposite_known: "Opposite known tastes",
      } as Record<string, string>
    )[c.fit_label ?? ""] ?? "Unknown fit"
  );
}
