import { z } from "zod";
import { criteria, mission, agentNames } from "./discovery";

const count = z.number().int().nonnegative();
const instant = z.iso.datetime({ offset: true });
export const status = z.enum([
  "running",
  "paused",
  "retryable",
  "completed",
  "cancelled",
  "failed",
]);
export const weekdays = [
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
  "Sunday",
];
const calendar = z.object({
  enabled: z.boolean(),
  paused: z.boolean(),
  frequency: z.enum(["daily", "weekly"]),
  weekday: z.number().int().min(0).max(6).nullable(),
  local_time: z.string().regex(/^([01]\d|2[0-3]):[0-5]\d$/),
  timezone: z
    .string()
    .min(1)
    .max(80)
    .regex(/^[A-Za-z0-9_+/-]+$/),
});
export const update = z.strictObject({
  revision: count,
  settings: z
    .strictObject({ ...calendar.shape, mission: criteria })
    .refine((s) => s.enabled || !s.paused)
    .refine((s) => (s.frequency === "weekly") === (s.weekday !== null)),
});
export type ScheduleUpdate = z.infer<typeof update>;

// FastAPI includes null optionals and empty observations. Never drop a custom
// template field on a full replacement. Unsupported templates stay read-only.
export function editableTemplate(raw: Record<string, unknown>) {
  const clean = Object.fromEntries(
    Object.entries(raw).filter(
      ([key, v]) =>
        v !== null &&
        !(key === "observations" && Array.isArray(v) && v.length === 0),
    ),
  );
  const result = criteria.safeParse(clean);
  return result.success ? result.data : null;
}
export const schedule = z.object({
  revision: count,
  settings: calendar.extend({
    mission: z.record(z.string(), z.unknown()).transform(editableTemplate),
  }),
  next_run_at: instant.nullable(),
  last_mission_id: z.uuid().nullable(),
  last_slot: instant.nullable(),
  last_status: status.nullable(),
});
export type Schedule = z.infer<typeof schedule>;
export function editable(data: Schedule): ScheduleUpdate | null {
  const parsed = update.safeParse({
    revision: data.revision,
    settings: data.settings,
  });
  return parsed.success ? parsed.data : null;
}
export function agentsOf(m: ScheduleUpdate["settings"]["mission"]) {
  return m.agents ?? (m.intent === "filters" ? [] : ["thriller"]);
}
export function inZone(instant: string, timezone: string) {
  const date = new Date(instant);
  try {
    return date.toLocaleString(undefined, {
      dateStyle: "medium",
      timeStyle: "short",
      timeZone: timezone,
    });
  } catch {
    return date.toISOString();
  }
}
export const daily = z.object({
  day: z.iso.date(),
  timezone: z.string(),
  manual: count,
  scheduled: count,
  statuses: z.record(z.string(), count),
  attempts: count,
  catalogue_calls: count,
  published_cards: count,
  distinct_films: count,
  agent_runs: z.record(z.string(), count),
  shown: count,
  dismissed: count,
  saved: count,
  ignored: count,
});
export const runs = z.array(
  z.object({
    id: z.uuid(),
    created_at: instant,
    status,
    result_count: count,
    catalogue_calls: count,
    selected_agents: z.array(z.string()),
    scheduled_for: instant.nullable(),
    reason: z.string().nullable(),
    routing_mode: z.string().nullable(),
    model_attempts: count,
  }),
);
export const report = mission.extend({
  status,
  created_at: instant,
  scheduled_for: instant.nullable(),
  attempts: count,
  catalogue_calls: count,
  graph_version: z.string(),
  profile_version: count.nullish(),
  shortfall: count.nullish(),
  branch: z.string().nullish(),
  failures: z.array(
    z.object({ attempt: count, node: z.string(), reason: z.string() }),
  ),
  routing: z
    .object({
      mode: z.string(),
      reason: z.string(),
      attempts: z.array(
        z.object({
          provider: z.string(),
          outcome: z.string(),
          elapsed_ms: count,
        }),
      ),
    })
    .nullish(),
});
export function participation(run: z.infer<typeof report>) {
  return [
    ...new Set(
      run.trace
        .map((t) => t.node)
        .filter((node) => Object.hasOwn(agentNames, node)),
    ),
  ];
}
export function canCancel(state: string) {
  return ["running", "retryable", "paused"].includes(state);
}
const historyParams = z.strictObject({
  limit: z
    .string()
    .regex(/^(?:[1-9]\d?|100)$/)
    .optional(),
  offset: z
    .string()
    .regex(/^\d{1,6}$/)
    .optional(),
  scheduled: z.enum(["true", "false"]).optional(),
  status: status.optional(),
});
const dailyParams = z.strictObject({
  day: z.iso
    .date()
    .refine((v) => Number(v.slice(0, 4)) >= 2 && Number(v.slice(0, 4)) <= 9998)
    .optional(),
});
export function activityParams(params: URLSearchParams, history: boolean) {
  if (new Set(params.keys()).size !== params.size) return null;
  const result = (history ? historyParams : dailyParams).safeParse(
    Object.fromEntries(params),
  );
  return result.success
    ? new URLSearchParams(result.data as Record<string, string>).toString()
    : null;
}
