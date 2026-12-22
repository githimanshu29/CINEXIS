import { z } from "zod";
import { levels } from "./discovery";

export const dimensions = Object.keys(levels) as (keyof typeof levels)[];
export type Dimension = keyof typeof levels;
export const dimension = z.enum(dimensions);
export function correctionFor(d: Dimension) {
  return z.strictObject({ choice: z.enum(levels[d]).nullable() });
}
const count = z.number().int().nonnegative();
const timestamp = z.iso.datetime({ offset: true });
const evidence = z.object({
  viewing_id: z.uuid(),
  question_id: z.string(),
  revision: count.positive(),
  updated_at: timestamp.nullable(),
  choice: z.string().nullable(),
  direction: z.enum(["for", "against", "unclear"]),
  reason: z.string(),
});
const source = z.object({
  title: z.string(),
  tmdb_id: count.positive().nullable(),
  watched_at: timestamp.nullable(),
  recorded_at: timestamp,
});
const preference = z.object({
  choices: z.array(z.string()),
  preferred: z.string().nullable(),
  status: z.enum([
    "unknown",
    "provisional",
    "consistent",
    "conflicted",
    "explicit",
  ]),
  has_contradiction: z.boolean(),
  evidence_count: count,
  supporting_views: count,
  opposing_views: count,
  evidence: z.array(evidence),
});
export const profile = z
  .object({
    version: count,
    rules_version: z.string(),
    sources: z.record(z.uuid(), source),
    forgotten_through: z.partialRecord(dimension, count),
    preferences: z.record(dimension, preference),
  })
  .refine((p) =>
    dimensions.every((d) => {
      const pref = p.preferences[d];
      return (
        pref.choices.length === levels[d].length &&
        pref.choices.every((c, i) => c === levels[d][i]) &&
        (pref.preferred === null || pref.choices.includes(pref.preferred)) &&
        (pref.preferred === null) ===
          ["unknown", "conflicted"].includes(pref.status) &&
        new Set(pref.evidence.map((e) => e.viewing_id)).size ===
          pref.evidence_count &&
        pref.evidence.every(
          (e) =>
            p.sources[e.viewing_id] &&
            (e.choice === null || pref.choices.includes(e.choice)),
        )
      );
    }),
  );
export type TasteProfile = z.infer<typeof profile>;
export type Preference = z.infer<typeof preference>;
export type Evidence = z.infer<typeof evidence>;
export type Source = z.infer<typeof source>;
export function groupEvidence(pref: Preference) {
  const groups = new Map<string, Evidence[]>();
  for (const item of pref.evidence) {
    const group = groups.get(item.viewing_id);
    if (group) group.push(item);
    else groups.set(item.viewing_id, [item]);
  }
  return [...groups];
}
export function firstDimension(p: TasteProfile) {
  const pick = (test: (v: Preference) => boolean) =>
    dimensions.find((d) => test(p.preferences[d]));
  return (
    pick((v) => v.has_contradiction) ??
    pick((v) => !!v.preferred) ??
    pick((v) => !!v.evidence_count) ??
    "pacing"
  );
}
export class ProfileConflict extends Error {
  constructor() {
    super(
      "Your profile changed elsewhere. Reload it and review the latest evidence before trying again.",
    );
  }
}
