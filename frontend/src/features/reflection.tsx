"use client";
import { useState } from "react";
import { Check, ArrowRight, Clock3, LockKeyhole } from "lucide-react";
import {
  answer,
  impacts,
  chooseOption,
  changes,
  type Preferences,
  type Question,
  type Answer,
  type Saved,
  type Summary,
  type Viewing,
} from "@/lib/check-in";
import { human } from "@/lib/films";

export function AnswerEditor({
  question: q,
  saved,
  guided,
  count,
  submit,
  back,
  busy,
}: {
  question: Question;
  saved?: Saved;
  guided: boolean;
  count: number;
  submit: (a: Answer) => void;
  back: () => void;
  busy: boolean;
}) {
  const [choices, setChoices] = useState(saved?.choices ?? []);
  const [impact, setImpact] = useState(saved?.impact ?? undefined);
  const [minute, setMinute] = useState(String(saved?.minute ?? ""));
  const [cue, setCue] = useState(saved?.scene_cue ?? "");
  const [error, setError] = useState("");
  const solo = q.id === "stopped_reason";
  const stage = guided && !solo ? count + 1 : null;
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (busy) return;
        const result = answer.safeParse({
          choices,
          impact,
          minute: minute ? Number(minute) : undefined,
          scene_cue: cue.trim() || undefined,
        });
        if (!result.success) {
          setError("Check your choices, minute and scene cue.");
          return;
        }
        setError("");
        submit(result.data);
      }}
    >
      {stage && (
        <div
          className="check-progress"
          aria-label={"Question " + stage + " of up to three"}
        >
          {[1, 2, 3].map((n) => (
            <i key={n} data-step={n <= stage} />
          ))}
        </div>
      )}
      <h3 aria-live="polite">{q.prompt}</h3>
      <p>
        {q.multiple ? "Choose all that apply." : "Choose one."}{" "}
        {saved ? "You can change your answer." : "This is optional."}
      </p>
      <div className="options">
        {q.options.map((value) => (
          <button
            type="button"
            key={value}
            aria-pressed={choices.includes(value)}
            onClick={() => setChoices(chooseOption(q, choices, value))}
          >
            {choices.includes(value) && <Check size={14} />}
            {value === "skip" ? "Prefer to skip" : human(value)}
          </button>
        ))}
      </div>
      {q.ask_impact && (
        <>
          <h4>Did that affect your enjoyment?</h4>
          <div className="options">
            {impacts.map((i) => (
              <button
                key={i}
                type="button"
                aria-pressed={impact === i}
                onClick={() => setImpact(impact === i ? undefined : i)}
              >
                {human(i)}
              </button>
            ))}
          </div>
        </>
      )}
      {q.accepts_scene && (
        <>
          <div className="scene-fields">
            <label>
              <span>
                <Clock3 size={15} />
                Minute
              </span>
              <input
                type="number"
                min="0"
                max="1000"
                step="1"
                value={minute}
                onChange={(e) => setMinute(e.target.value)}
                placeholder="Optional"
              />
            </label>
            <label>
              <span>
                <LockKeyhole size={15} />
                Private scene cue
              </span>
              <input
                type="text"
                value={cue}
                onChange={(e) => setCue(e.target.value)}
                placeholder="Describe a moment (optional)"
                maxLength={180}
                autoComplete="off"
              />
            </label>
          </div>
          <small>
            These details stay in this viewing and are excluded from scoring and
            model requests.
          </small>
        </>
      )}
      {error && <p role="alert">{error}</p>}
      <div className="actions">
        <button className="primary" disabled={busy || !choices.length}>
          {busy ? "Saving…" : saved ? "Update answer" : "Save answer"}
          <ArrowRight size={16} />
        </button>
        <button type="button" onClick={back}>
          {guided ? "Skip" : saved ? "Cancel edit" : "Back to questions"}
        </button>
      </div>
    </form>
  );
}

function description(s: Summary) {
  return (
    (s.preferred ? human(s.preferred) + " · " : "") +
    human(s.status) +
    (s.has_contradiction && s.status !== "conflicted"
      ? " · Mixed evidence"
      : "")
  );
}
export function Memory({
  view,
  before,
}: {
  view: Viewing;
  before: Preferences;
}) {
  const summary = view.preference_summary;
  const changed = changes(before, summary);
  const evidence = Array.from(new Set(view.learning.map((s) => s.dimension)));
  const dimensions = Array.from(new Set([...changed, ...evidence]));
  return (
    <div className="memory-diff">
      <h4>Taste profile</h4>
      <p>
        {changed.length
          ? "Changes since you opened this check-in."
          : "No change to your taste summary in this session."}
      </p>
      {!view.learning.length && (
        <small>
          {view.answers.length
            ? "These answers currently add no preference evidence."
            : "You can return from History at any time."}
        </small>
      )}
      {dimensions.map((dim) => {
        const now = summary[dim],
          prev = before[dim];
        if (!now) return null;
        const signals = view.learning.filter((s) => s.dimension === dim);
        const differs = changed.includes(dim);
        return (
          <div className="memory-line" key={dim}>
            <strong>{human(dim)}</strong>
            <div>
              {differs && description(prev) !== description(now) && (
                <>
                  {description(prev)} <ArrowRight size={14} />
                </>
              )}
              <b>{description(now)}</b>
            </div>
            <small>
              {differs && prev.evidence_count !== now.evidence_count
                ? prev.evidence_count + " → "
                : ""}
              {now.evidence_count}{" "}
              {now.evidence_count === 1 ? "viewing" : "viewings"} with evidence
              · {now.supporting_views} supporting · {now.opposing_views}{" "}
              opposing
            </small>
            {now.has_contradiction && (
              <small>Some of your answers disagree.</small>
            )}
            {signals.map((s) => (
              <p key={s.question_id}>{s.reason}</p>
            ))}
          </div>
        );
      })}
    </div>
  );
}
