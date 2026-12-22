import { z } from "zod";
import { card } from "./discovery";

export const statuses = {
  watching: "Still watching",
  stopped: "Stopped early",
  finished: "Finished",
} as const;
const status = z.enum(["finished", "stopped", "watching"]);
const rating = z.number().min(1).max(10).multipleOf(0.5);
const title = z
  .string()
  .trim()
  .min(1)
  .max(250)
  .refine((v) => !v.includes("\0"));
const movieId = z.number().int().positive().max(2147483647);
const fields = {
  status,
  rating: rating.nullable().optional(),
  watched_at: z.iso.datetime().nullable().optional(),
};
export const log = z
  .strictObject({
    ...fields,
    id: z.uuid(),
    tmdb_id: movieId.optional(),
    title: title.optional(),
  })
  .refine((v) => (v.tmdb_id === undefined) !== (v.title === undefined));
export const reviewSchema = z.object({
  detail: z.object({
    code: z.literal("incompatible_answers"),
    questions: z.array(z.string().regex(/^[a-z_]+$/)).min(1),
    profile_version: z.number().int().nonnegative(),
  }),
});
export class AnswerReview extends Error {
  constructor(readonly detail: z.infer<typeof reviewSchema>["detail"]) {
    super("Review the affected answers before changing status.");
  }
}
export const patch = z
  .strictObject({
    ...fields,
    status: status.optional(),
    revision: z.number().int().positive(),
    check_in_dismissed: z.boolean().optional(),
    confirmed_removal_at_version: z.number().int().nonnegative().optional(),
  })
  .refine((v) => Object.keys(v).some((k) => k !== "revision"))
  .refine((v) => v.confirmed_removal_at_version === undefined || !!v.status)
  .transform(({ confirmed_removal_at_version, ...changes }) => ({
    ...changes,
    ...(confirmed_removal_at_version !== undefined && {
      discard_incompatible_at_version: confirmed_removal_at_version,
    }),
  }));
const paging = {
  offset: z
    .string()
    .regex(/^\d{1,6}$/)
    .optional(),
  limit: z
    .string()
    .regex(/^(?:[1-9]\d?|100)$/)
    .optional(),
};
const historyFilter = z.strictObject({
  ...paging,
  title: title.optional(),
  status: status.optional(),
  tmdb_id: z
    .string()
    .regex(/^\d+$/)
    .refine((v) => movieId.safeParse(Number(v)).success)
    .optional(),
});
export function listParams(params: URLSearchParams, history: boolean) {
  if (new Set(params.keys()).size !== params.size) return null;
  const result = (history ? historyFilter : z.strictObject(paging)).safeParse(
    Object.fromEntries(params),
  );
  return result.success
    ? new URLSearchParams(result.data as Record<string, string>).toString()
    : null;
}
export const savedPicks = z.array(
  z.object({
    mission_id: z.uuid(),
    saved_at: z.iso.datetime({ offset: true }),
    card,
  }),
);
export const entry = z.object({
  id: z.uuid(),
  title: z.string(),
  status,
  rating: rating.nullable(),
  revision: z.number().int().positive(),
  recorded_at: z.iso.datetime({ offset: true }),
  watched_at: z.iso.datetime({ offset: true }).nullable(),
  check_in_dismissed: z.boolean(),
  tmdb_id: movieId.nullable(),
});
export type Entry = z.infer<typeof entry>;
export const historySchema = z.array(entry);

export function localMinute(iso?: string | null) {
  if (!iso) return "";
  const d = new Date(iso);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60_000)
    .toISOString()
    .slice(0, 16);
}
export function watchTime(value: string) {
  if (!value) return null;
  const d = new Date(value);
  if (!Number.isFinite(d.valueOf()) || localMinute(d.toISOString()) !== value)
    throw new Error("Enter a valid local date and time.");
  return d.toISOString();
}
export function correction(
  view: Entry,
  next: { status: Entry["status"]; rating: number | null; time: string },
) {
  return {
    revision: view.revision,
    ...(next.status !== view.status && { status: next.status }),
    ...(next.rating !== view.rating && { rating: next.rating }),
    ...(next.time !== localMinute(view.watched_at) && {
      watched_at: watchTime(next.time),
    }),
  };
}
