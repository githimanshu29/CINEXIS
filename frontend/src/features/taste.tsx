"use client";
import { useRef, useState } from "react";
import { useQuery, useQueryClient, useMutation } from "@tanstack/react-query";
import {
  ArrowUpRight,
  ArrowLeft,
  Check,
  ChevronRight,
  RefreshCw,
  Fingerprint,
  TriangleAlert,
  RotateCcw,
  EyeOff,
} from "lucide-react";
import { api } from "@/lib/api";
import { human } from "@/lib/films";
import {
  dimensions,
  profile,
  firstDimension,
  groupEvidence,
  ProfileConflict,
  type Dimension,
  type TasteProfile,
  type Preference,
  type Evidence,
  type Source,
} from "@/lib/taste";

const labels: Record<Dimension, string> = {
  psychological_tension: "Psychological tension",
  narrative_complexity: "Story complexity",
  pacing: "Pacing",
  emotional_intensity: "Emotional intensity",
  ending_ambiguity: "Ending ambiguity",
};
const prompts: Record<Dimension, string> = {
  psychological_tension: "How much tension do you enjoy?",
  narrative_complexity: "How intricate should the story be?",
  pacing: "How quickly should the story move?",
  emotional_intensity: "How strongly do you want to feel it?",
  ending_ambiguity: "How much should the ending leave open?",
};
const statusText = {
  unknown: "No clear preference",
  provisional: "Early signal",
  consistent: "Consistent",
  explicit: "Set by you",
  conflicted: "Conflicting answers",
};
const contextText: Record<Preference["status"], string> = {
  unknown: "No level is used in ranking yet.",
  conflicted:
    "Your check-ins disagree. Ranking skips this preference unless you select a level or set a temporary mood.",
  provisional:
    "One viewing supports this choice. It carries half weight when the film has matching evidence.",
  consistent:
    "Multiple viewings support this choice. It carries full weight where film evidence is available.",
  explicit:
    "Your choice takes priority over check-ins for future rankings. You can still use a temporary mood.",
};
type Update = { kind: "set"; choice: string } | { kind: "clear" | "forget" };
type Resume = (id: string) => void;
function count(n: number) {
  return n + " " + (n === 1 ? "viewing" : "viewings");
}
function stamp(value: string) {
  return new Date(value).toLocaleDateString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}
// Decorative contour lines. The labeled tracks below carry the actual data.
function Print() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 540 230"
      className="taste-print"
      fill="none"
    >
      <g transform="rotate(-23 270 130)">
        {Array.from({ length: 33 }, (_, i) => {
          const r = 11 + i * 6.7;
          return (
            <path
              key={i}
              d={`M ${265 - r} ${135 + r * 1.55} Q ${275 - r * 1.6} ${120 + r * 0.45} ${270 - r} 104 C ${270 - r * 0.65} ${104 - r * 1.45} ${270 + r * 0.9} ${104 - r * 1.34} ${270 + r} 104 S ${261 + r * 0.8} ${120 + r * 1.4} ${287 + r * 0.84} ${129 + r * 1.7}`}
              stroke="currentColor"
              strokeWidth={i % 5 === 0 ? 2 : 1.2}
              strokeDasharray={i % 4 === 0 ? "56 10 270 8" : "none"}
            />
          );
        })}
      </g>
    </svg>
  );
}
export function Taste({
  resume,
  start,
}: {
  resume: Resume;
  start: () => void;
}) {
  const query = useQuery({
    queryKey: ["profile"],
    queryFn: () => api("profile", profile),
    staleTime: 0,
    refetchOnWindowFocus: true,
  });
  const [selection, pick] = useState<Dimension>();
  const [notice, announce] = useState<{ version: number; message: string }>();
  const panel = useRef<HTMLDivElement>(null);
  const data = query.data;
  const current = selection ?? (data ? firstDimension(data) : "pacing");
  function choose(d: Dimension) {
    announce(undefined);
    pick(d);
    if (matchMedia("(max-width: 850px)").matches)
      requestAnimationFrame(() => {
        panel.current?.scrollIntoView({ block: "start" });
        panel.current?.focus({ preventScroll: true });
      });
  }
  const total = data ? Object.keys(data.sources).length : 0;
  const conflicts = data
    ? dimensions.filter((d) => data.preferences[d].has_contradiction).length
    : 0;
  return (
    <div className="taste">
      <div className="taste-heading">
        <Print />
        <div className="twin-label">
          <Fingerprint size={17} />
          Digital twin
        </div>
        <h1>Taste profile</h1>
        {data && (
          <p>
            {total
              ? count(total) + " contributing"
              : "No check-in evidence yet"}
            {conflicts > 0 &&
              " · " +
                conflicts +
                " " +
                (conflicts === 1 ? "dimension" : "dimensions") +
                " with mixed evidence"}
          </p>
        )}
      </div>
      {query.isPending && <p role="status">Loading your taste profile…</p>}
      {query.error && (
        <div role="alert">
          {query.error.message}{" "}
          <button className="link" onClick={() => query.refetch()}>
            Retry
          </button>
        </div>
      )}
      {data && (
        <div className="taste-columns">
          <div className="taste-index" id="taste-index">
            <div className="taste-top">
              <h2>Preferences</h2>
              <button
                disabled={query.isFetching}
                aria-label="Refresh taste profile"
                onClick={() => {
                  announce(undefined);
                  query.refetch();
                }}
              >
                <RefreshCw size={15} />v{data.version}
              </button>
            </div>
            <div role="group" aria-label="Taste dimensions">
              {dimensions.map((d) => {
                const p = data.preferences[d];
                return (
                  <button
                    className="dimension"
                    key={d}
                    onClick={() => choose(d)}
                    aria-pressed={d === current}
                    aria-controls="taste-panel"
                  >
                    <span>
                      <strong>{labels[d]}</strong>
                      <small>
                        {p.preferred ? human(p.preferred) + " · " : ""}
                        {statusText[p.status]}
                        {p.has_contradiction && (
                          <TriangleAlert
                            aria-label="Mixed evidence"
                            size={14}
                          />
                        )}
                      </small>
                    </span>
                    <span className="level-track" aria-hidden="true">
                      {p.choices.map((c) => (
                        <i key={c} data-selected={c === p.preferred} />
                      ))}
                    </span>
                    <ChevronRight size={16} />
                  </button>
                );
              })}
            </div>
            <p className="taste-note">
              The three marks show the selected level, from low to high. Empty
              marks mean no level has been chosen.
            </p>
            {!total && (
              <button className="link" onClick={start}>
                Find a film to log <ArrowUpRight size={16} />
              </button>
            )}
          </div>
          <div
            className="taste-panel"
            id="taste-panel"
            tabIndex={-1}
            ref={panel}
          >
            <button
              className="taste-back"
              onClick={() => {
                document
                  .querySelector<HTMLButtonElement>(
                    ".dimension[aria-pressed=true]",
                  )
                  ?.focus();
                document.getElementById("taste-index")?.scrollIntoView();
              }}
            >
              <ArrowLeft size={15} />
              All preferences
            </button>
            {notice?.version === data.version && (
              <p role="status" className="profile-notice">
                <Check size={16} />
                {notice.message}
              </p>
            )}
            <Inspector
              key={current + ":" + data.version}
              data={data}
              dim={current}
              resume={resume}
              busy={query.isFetching || !!query.error}
              notify={(message, version) => {
                pick((previous) => previous ?? current);
                announce({ message, version });
              }}
            />
          </div>
        </div>
      )}
    </div>
  );
}

function Inspector({
  data,
  dim,
  busy,
  notify,
  resume,
}: {
  data: TasteProfile;
  dim: Dimension;
  busy: boolean;
  notify: (msg: string, version: number) => void;
  resume: Resume;
}) {
  const client = useQueryClient();
  const p = data.preferences[dim];
  const [action, propose] = useState<Update>();
  const [limit, show] = useState(4);
  const groups = groupEvidence(p);
  const edit = useMutation({
    mutationFn: (change: Update) =>
      api(
        "preferences/" + dim + "?expected_version=" + data.version,
        profile,
        change.kind === "forget" ? "DELETE" : "PATCH",
        change.kind === "forget"
          ? undefined
          : { choice: change.kind === "set" ? change.choice : null },
      ),
    onMutate: async () => {
      await client.cancelQueries({ queryKey: ["profile"] });
    },
    onSuccess: async (next, change) => {
      await client.cancelQueries({ queryKey: ["profile"] });
      client.setQueryData<TasteProfile>(["profile"], (current) =>
        current && current.version > next.version ? current : next,
      );
      client.removeQueries({ queryKey: ["view"], type: "inactive" });
      propose(undefined);
      notify(
        change.kind === "set"
          ? labels[dim] + " set to " + human(change.choice) + "."
          : change.kind === "clear"
            ? "Correction cleared. Using your check-ins again."
            : "Earlier " +
              labels[dim].toLowerCase() +
              " evidence excluded. Your viewing history is unchanged.",
        next.version,
      );
    },
  });
  const locked = busy || edit.isPending;
  const stale = edit.error instanceof ProfileConflict;
  const boundary = data.forgotten_through[dim];
  const selected = action?.kind === "set" ? action.choice : p.preferred;
  function stage(next?: Update) {
    edit.reset();
    propose(next);
  }
  return (
    <section className="dimension-detail">
      <div className="taste-top">
        <h2>{labels[dim]}</h2>
        <span>{statusText[p.status]}</span>
      </div>
      <p>{contextText[p.status]}</p>
      {p.has_contradiction && p.status === "explicit" && (
        <p className="twin-warning">
          <TriangleAlert size={16} />
          Some check-ins disagree with this choice.
        </p>
      )}
      {boundary !== undefined && (
        <small>
          Earlier answers through profile v{boundary} are excluded here. New
          answers can still contribute.
        </small>
      )}
      <fieldset disabled={locked || stale}>
        <legend>{prompts[dim]}</legend>
        <div className="level-buttons">
          {p.choices.map((c) => (
            <button
              key={c}
              aria-pressed={selected === c}
              onClick={() =>
                stage(
                  p.status === "explicit" && p.preferred === c
                    ? undefined
                    : { kind: "set", choice: c },
                )
              }
            >
              {selected === c && <Check size={15} />}
              {human(c)}
            </button>
          ))}
        </div>
        {!action && (
          <div className="twin-tools">
            {p.status === "explicit" && (
              <button onClick={() => stage({ kind: "clear" })}>
                <RotateCcw size={14} />
                Clear correction
              </button>
            )}
            {(p.status === "explicit" || p.evidence_count > 0) && (
              <button onClick={() => stage({ kind: "forget" })}>
                <EyeOff size={15} />
                Forget preference
              </button>
            )}
          </div>
        )}
        {action && (
          <div
            className="twin-confirm"
            role="group"
            aria-label="Review preference change"
          >
            <p>
              {action.kind === "set"
                ? "Use " +
                  human(action.choice) +
                  " for future recommendations. Your check-ins stay intact."
                : action.kind === "clear"
                  ? "Clear your choice and let the retained check-ins determine this preference again?"
                  : "Forget " +
                    labels[dim].toLowerCase() +
                    "? This clears your correction and excludes previous answers for this dimension. It keeps your diary and past recommendations. Editing old answers won’t restore their influence. This can’t be undone."}
            </p>
            <button
              className="primary"
              onClick={() => edit.mutate(action)}
              disabled={locked}
            >
              {edit.isPending
                ? "Saving…"
                : action.kind === "forget"
                  ? "Confirm forget"
                  : action.kind === "clear"
                    ? "Confirm clear"
                    : "Save preference"}
            </button>
            <button onClick={() => stage()}>Cancel</button>
          </div>
        )}
      </fieldset>
      {edit.error && (
        <p role="alert">
          {edit.error.message}{" "}
          <button
            className="link"
            disabled={busy}
            onClick={() => {
              stage();
              void client.invalidateQueries({ queryKey: ["profile"] });
            }}
          >
            Reload profile
          </button>
        </p>
      )}
      <div className="taste-top sources-heading">
        <h3>Check-in evidence</h3>
        <small>{count(p.evidence_count)}</small>
      </div>
      {!groups.length ? (
        <p>
          No retained answers for this dimension. Set a preference above or let
          future check-ins inform it.
        </p>
      ) : (
        <>
          {p.preferred && (
            <small>
              {p.supporting_views} supporting · {p.opposing_views} opposing the
              current preference
            </small>
          )}
          {groups.slice(0, limit).map(([id, items]) => (
            <SourceRow
              key={id}
              source={data.sources[id]}
              entries={items}
              open={() => resume(id)}
            />
          ))}
          {groups.length > limit && (
            <button
              className="link more-evidence"
              onClick={() => show(limit + 6)}
            >
              Show more viewings ({groups.length - limit})
            </button>
          )}
        </>
      )}
    </section>
  );
}

function SourceRow({
  source,
  entries,
  open,
}: {
  source: Source;
  entries: Evidence[];
  open: () => void;
}) {
  return (
    <div className="taste-source">
      <button
        onClick={open}
        aria-label={
          "Review check-in for " +
          source.title +
          ", " +
          (source.watched_at ? "watched " : "logged ") +
          stamp(source.watched_at ?? source.recorded_at)
        }
      >
        <span>
          <strong>{source.title}</strong>
          <small>
            {source.watched_at ? "Watched" : "Logged"}{" "}
            {stamp(source.watched_at ?? source.recorded_at)}
            {source.tmdb_id ? " · TMDB #" + source.tmdb_id : ""}
          </small>
        </span>
        <ArrowUpRight size={18} />
      </button>
      {entries.map((e) => (
        <div className="observation" key={e.question_id}>
          <span data-direction={e.direction}>
            {e.direction === "unclear"
              ? "Unclear"
              : (e.direction === "for" ? "For " : "Against ") +
                human(e.choice ?? "")}
          </span>
          <div>
            {e.reason}
            <small>
              {human(e.question_id)} · Revision {e.revision}
              {e.updated_at ? " · " + stamp(e.updated_at) : ""}
            </small>
          </div>
        </div>
      ))}
    </div>
  );
}
