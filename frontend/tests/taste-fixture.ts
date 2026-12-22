import { levels } from "../src/lib/discovery";
import {
  dimensions,
  type Preference,
  type Dimension,
  type TasteProfile,
} from "../src/lib/taste";
export const first = "00000000-0000-4000-8000-000000000001",
  second = "00000000-0000-4000-8000-000000000002";
const date = "2026-12-04T10:00:00Z";
export function emptyPreference(d: Dimension): Preference {
  return {
    choices: [...levels[d]],
    preferred: null,
    status: "unknown",
    has_contradiction: false,
    evidence_count: 0,
    supporting_views: 0,
    opposing_views: 0,
    evidence: [],
  };
}
export function fixture(): TasteProfile {
  const preferences = Object.fromEntries(
    dimensions.map((d) => [d, emptyPreference(d)]),
  ) as TasteProfile["preferences"];
  const base = {
    viewing_id: first,
    updated_at: date,
    revision: 1,
    question_id: "pacing",
  };
  preferences.pacing = {
    ...preferences.pacing,
    status: "conflicted",
    has_contradiction: true,
    evidence_count: 2,
    evidence: [
      {
        ...base,
        direction: "for",
        choice: "slow",
        reason: "Chosen for similar films in this check-in",
      },
      {
        ...base,
        direction: "unclear",
        choice: null,
        question_id: "liked",
        reason: "Liked pacing, preferred level unspecified",
      },
      {
        ...base,
        viewing_id: second,
        updated_at: "2026-12-08T10:00:00Z",
        direction: "for",
        choice: "fast",
        reason: "Chosen for similar films in this check-in",
      },
    ],
  };
  preferences.ending_ambiguity = {
    ...preferences.ending_ambiguity,
    preferred: "open",
    status: "provisional",
    evidence_count: 1,
    supporting_views: 1,
    evidence: [
      {
        ...base,
        direction: "for",
        choice: "open",
        question_id: "ending",
        reason: "Ambiguity helped enjoyment",
      },
    ],
  };
  const source = {
    title: "Night ferry",
    tmdb_id: 301,
    recorded_at: date,
    watched_at: null,
  };
  return {
    preferences,
    version: 4,
    rules_version: "1",
    sources: {
      [first]: source,
      [second]: { ...source, recorded_at: "2026-12-08T10:00:00Z" },
    },
    forgotten_through: {},
  };
}
