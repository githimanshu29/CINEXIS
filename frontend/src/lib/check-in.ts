import { z } from "zod";
import { entry } from "./library";
import { toggle } from "./films";
const code = z.string().regex(/^[a-z_]{1,32}$/);
export const impacts = ["helped", "hurt", "mixed", "unsure"] as const;
const minute = z.number().int().min(0).max(1000);
const cue = z
  .string()
  .trim()
  .min(1)
  .max(180)
  .refine((v) => !v.includes("\0"));
export const answer = z
  .strictObject({
    choices: z.array(code).min(1).max(15),
    impact: z.enum(impacts).optional(),
    minute: minute.optional(),
    scene_cue: cue.optional(),
  })
  .refine(
    ({ choices }) =>
      new Set(choices).size === choices.length &&
      (choices.length === 1 || !choices.some(exclusive)),
  );
export type Answer = z.infer<typeof answer>;
const saved = z.object({
  question_id: code,
  choices: z.array(code),
  impact: z.enum(impacts).nullish(),
  minute: minute.nullish(),
  scene_cue: z.string().nullish(),
  revision: z.number().int().positive(),
});
const question = z.object({
  id: code,
  prompt: z.string(),
  options: z.array(code),
  multiple: z.boolean(),
  ask_impact: z.boolean(),
  accepts_scene: z.boolean(),
});
const state = z.enum([
  "unknown",
  "provisional",
  "consistent",
  "conflicted",
  "explicit",
]);
const summary = z.object({
  preferred: code.nullable(),
  status: state,
  has_contradiction: z.boolean(),
  evidence_count: z.number().int().nonnegative(),
  supporting_views: z.number().int().nonnegative(),
  opposing_views: z.number().int().nonnegative(),
});
export const viewing = entry.extend({
  question_version: z.string(),
  profile_version: z.number().int().nonnegative(),
  suggested_question_id: code.nullable(),
  remaining_questions: z.array(question),
  answered_questions: z.array(question),
  answers: z.array(saved),
  preference_summary: z.record(code, summary),
  learning: z.array(
    z.object({
      dimension: code,
      reason: z.string(),
      question_id: code,
      direction: z.enum(["for", "against", "unclear"]),
    }),
  ),
});
export type Viewing = z.infer<typeof viewing>;
export type Question = z.infer<typeof question>;
export type Saved = z.infer<typeof saved>;
export type Summary = z.infer<typeof summary>;
export type Preferences = Viewing["preference_summary"];

function exclusive(value: string) {
  return ["none", "skip", "nothing"].includes(value);
}
export function chooseOption(q: Question, previous: string[], value: string) {
  if (!q.options.includes(value)) return previous;
  if (!q.multiple || exclusive(value)) return [value];
  return toggle(
    previous.filter((v) => !exclusive(v)),
    value,
  );
}
export function changes(before: Preferences, after: Preferences) {
  return Object.keys(after).filter((d) => {
    const old = before[d],
      current = after[d];
    return (
      old &&
      (Object.keys(current) as (keyof Summary)[]).some(
        (k) => old[k] !== current[k],
      )
    );
  });
}
