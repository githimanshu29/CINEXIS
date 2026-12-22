"use client";
import { useRef, useState, type FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowUpRight, Check, SlidersHorizontal, Timer } from "lucide-react";
import {
  agentNames,
  levels,
  focuses,
  filters,
  mission,
  published,
  type Shelf,
} from "@/lib/discovery";
import { api } from "@/lib/api";
import { human, toggle } from "@/lib/films";
import { useSubmission } from "./use-submission";

const moods: Record<string, Record<string, string>> = {
  "Easy watch": {
    psychological_tension: "gentle",
    narrative_complexity: "straightforward",
  },
  "Keep me guessing": {
    psychological_tension: "intense",
    narrative_complexity: "layered",
  },
  "Slow burn": { pacing: "slow", psychological_tension: "moderate" },
  "Move me": { emotional_intensity: "intense" },
};

export function RunDiscovery({
  done,
  current,
}: {
  done: (s: Shelf) => void;
  current: number[];
}) {
  const [agents, select] = useState(Object.keys(agentNames));
  const [direct, setDirect] = useState(false);
  const [preferences, setPrefs] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  const client = useQueryClient();
  const submission = useSubmission();
  const expires = useRef({ id: "", date: "" });
  const run = useMutation({
    mutationFn: (body: ReturnType<typeof filters.parse>) =>
      api("missions", mission, "POST", body),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["runs"] });
      void client.invalidateQueries({ queryKey: ["discover"] });
    },
  });
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (run.isPending) return;
    const data = new FormData(e.currentTarget);
    const get = (name: string) => String(data.get(name) ?? "").trim();
    const number = (name: string) =>
      get(name) ? Number(get(name)) : undefined;
    const text = get("exclude");
    const exclude = [
      ...new Set([
        ...(get("skipCurrent") ? current : []),
        ...text
          .split(/[,\s]+/)
          .filter(Boolean)
          .map(Number),
      ]),
    ];
    const input = {
      intent: direct
        ? "filters"
        : get("investigate")
          ? "investigation"
          : "specialists",
      agents: direct ? undefined : agents,
      sci_fi_focus: get("focus") || undefined,
      year_from: number("from"),
      year_to: number("to"),
      max_runtime: number("runtime"),
      original_language: get("language").toLowerCase() || undefined,
      origin_country: get("country").toUpperCase() || undefined,
      signals_region: get("region").toUpperCase() || undefined,
      diversify_languages: !!get("diverse"),
      limit: number("count"),
      exclude,
    };
    // Use the same expiration across retries so the server sees an identical spec.
    const { id } = submission({ ...input, preferences });
    if (expires.current.id !== id)
      expires.current = {
        id,
        date: new Date(Date.now() + 4 * 3600000).toISOString(),
      };
    const context = Object.keys(preferences).length
      ? { preferences, expires_at: expires.current.date }
      : undefined;
    const parsed = filters.safeParse({ ...input, id, context });
    if (!parsed.success) {
      setError(
        parsed.error.issues[0].message.startsWith("Start year")
          ? parsed.error.issues[0].message
          : "Check the film IDs, years and two-letter codes in your filters.",
      );
      return;
    }
    setError("");
    run.mutate(parsed.data, {
      onSuccess: (r, body) => {
        if (r.status === "completed") done(published(r, body.limit ?? 5));
      },
    });
  }
  return (
    <form className="tuning" onSubmit={submit}>
      <h2>Tune picks</h2>
      <p>Use your current taste profile to rank verified matches.</p>
      <fieldset disabled={run.isPending}>
        <div className="switcher" role="group" aria-label="Search strategy">
          {["Specialists", "Filters only"].map((label, i) => (
            <button
              type="button"
              aria-pressed={direct === !!i}
              key={label}
              onClick={() => setDirect(!!i)}
            >
              {label}
            </button>
          ))}
        </div>
        {!direct ? (
          <>
            <div className="options">
              {Object.entries(agentNames).map(([id, label]) => (
                <button
                  key={id}
                  type="button"
                  aria-pressed={agents.includes(id)}
                  onClick={() => select(toggle(agents, id))}
                >
                  {agents.includes(id) && <Check size={15} />}
                  {label}
                </button>
              ))}
            </div>
            <small>
              {agents.length
                ? "A film needs support from at least one chosen specialist."
                : "Choose a specialist or use Filters only."}
            </small>
          </>
        ) : (
          <small>
            Skip specialists and apply catalogue constraints directly.
          </small>
        )}
        <div className="fields">
          <label>
            Maximum runtime
            <span className="unit">
              <input
                type="number"
                name="runtime"
                min="1"
                max="1000"
                placeholder="Any"
              />
              <span>min</span>
            </span>
          </label>
          <label>
            Number of picks
            <select name="count" defaultValue="5">
              {[1, 2, 3, 4, 5].map((n) => (
                <option key={n}>{n}</option>
              ))}
            </select>
          </label>
        </div>
        <section className="mood">
          <h3>Tonight’s mood</h3>
          <div className="options">
            {Object.entries(moods).map(([m, p]) => (
              <button
                type="button"
                key={m}
                aria-pressed={preferences === p}
                onClick={() => setPrefs(preferences === p ? {} : p)}
              >
                {m}
              </button>
            ))}
          </div>
          <small>
            <Timer size={14} />{" "}
            {Object.keys(preferences).length
              ? "Temporary for four hours. Only used where the film has matching evidence."
              : "Optional for this mission. Your saved taste stays unchanged."}
          </small>
          {Object.keys(preferences).length > 0 && (
            <p>
              {Object.entries(preferences)
                .map(([k, v]) => human(k) + " · " + human(v))
                .join(" / ")}{" "}
              <button
                type="button"
                className="link"
                onClick={() => setPrefs({})}
              >
                Clear
              </button>
            </p>
          )}
        </section>
        <details>
          <summary>Adjust taste dimensions</summary>
          <div className="fields">
            {Object.entries(levels).map(([k, choices]) => (
              <label key={k}>
                {human(k)}
                <select
                  value={preferences[k] ?? ""}
                  onChange={(e) => {
                    const next = { ...preferences };
                    if (e.target.value) next[k] = e.target.value;
                    else delete next[k];
                    setPrefs(next);
                  }}
                >
                  <option value="">Use profile</option>
                  {choices.map((v) => (
                    <option key={v} value={v}>
                      {human(v)}
                    </option>
                  ))}
                </select>
              </label>
            ))}
          </div>
        </details>
        <details>
          <summary>
            <SlidersHorizontal size={16} /> More filters
          </summary>
          <div className="fields">
            <label>
              From year
              <input
                name="from"
                type="number"
                min="1880"
                max="2200"
                placeholder="Any"
              />
            </label>
            <label>
              Through year
              <input
                name="to"
                type="number"
                min="1880"
                max="2200"
                placeholder="Any"
              />
            </label>
            <label>
              Original language
              <input
                name="language"
                pattern="[a-zA-Z]{2}"
                maxLength={2}
                placeholder="e.g. ko"
              />
            </label>
            <label>
              Country of origin
              <input
                name="country"
                pattern="[a-zA-Z]{2}"
                maxLength={2}
                placeholder="e.g. KR"
              />
            </label>
          </div>
          {current.length > 0 && (
            <label className="row">
              <input type="checkbox" name="skipCurrent" />
              Exclude the current picks for this search
            </label>
          )}
          <label>
            Exclude TMDB film IDs
            <input
              name="exclude"
              placeholder="Separate IDs with commas"
              inputMode="text"
              pattern="[0-9, ]+"
            />
          </label>
          {!direct && agents.includes("sci_fi") && (
            <label>
              Require a Sci-Fi theme
              <select name="focus">
                <option value="">No requirement</option>
                {focuses.map((f) => (
                  <option key={f} value={f}>
                    {human(f)}
                  </option>
                ))}
              </select>
            </label>
          )}
          {!direct && agents.includes("thriller") && (
            <label className="row">
              <input type="checkbox" name="investigate" />
              Require an investigative thriller
            </label>
          )}
          <label className="row">
            <input type="checkbox" name="diverse" />
            Prefer different languages in ties
          </label>
        </details>
        <details>
          <summary>Trending and in cinemas</summary>
          <label>
            Now playing region
            <input
              name="region"
              maxLength={2}
              pattern="[a-zA-Z]{2}"
              placeholder="e.g. IN"
            />
          </label>
          <small>
            Enter a country code to include TMDB’s global trending and regional
            now playing feeds. All filters still apply.
          </small>
        </details>
      </fieldset>
      <div className="submit-line">
        {error && <p role="alert">{error}</p>}
        {run.error && <p role="alert">{run.error.message}</p>}
        {run.data && run.data.status !== "completed" && (
          <p role="status">
            Mission {human(run.data.status)} ·{" "}
            {human(run.data.reason ?? "unknown")}. Check Activity for the trace.
          </p>
        )}
        <button
          className="primary"
          disabled={run.isPending || (!direct && !agents.length)}
        >
          {run.isPending
            ? "Finding films…"
            : run.error
              ? "Retry mission"
              : "Find films"}{" "}
          <ArrowUpRight size={19} />
        </button>
      </div>
    </form>
  );
}
