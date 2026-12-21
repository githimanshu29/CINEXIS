"use client";
import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, mission, viewing, type Mission, type Viewing } from "@/lib/api";
import { human, toggle, type Film } from "@/lib/films";
import { Sparkles } from "lucide-react";

// A retry of the same submission keeps its UUID even when the response was lost.
function useSubmission() {
  const ref = useRef({ key: "", id: "" });
  return (input: object) => {
    const key = JSON.stringify(input);
    if (ref.current.key !== key) ref.current = { key, id: crypto.randomUUID() };
    return { ...input, id: ref.current.id };
  };
}
export function RunDiscovery({ done }: { done: (run: Mission) => void }) {
  const [agents, select] = useState(["thriller", "sci_fi", "hidden_gems"]);
  const [limit, change] = useState("");
  const [diverse, set] = useState(false);
  const client = useQueryClient();
  const submission = useSubmission();
  const run = useMutation({
    mutationFn: () =>
      api(
        "missions",
        mission,
        "POST",
        submission({
          agents,
          max_runtime: limit ? Number(limit) : undefined,
          diversify_languages: diverse,
        }),
      ),
    onSuccess: (r) => {
      client.invalidateQueries({ queryKey: ["runs"] });
      if (r.results.length) done(r);
    },
  });
  return (
    <>
      <h2>Tune picks</h2>
      <p>
        Run a discovery mission with your taste profile and TMDB. Find up to
        five films you haven’t logged.
      </p>
      <fieldset disabled={run.isPending}>
        <legend>Specialists</legend>
        <div className="options">
          {Object.entries({
            thriller: "Thriller",
            sci_fi: "Sci-Fi",
            hidden_gems: "Hidden gems",
          }).map(([key, label]) => (
            <button
              key={key}
              aria-pressed={agents.includes(key)}
              onClick={() => select(toggle(agents, key))}
            >
              {label}
            </button>
          ))}
        </div>
        <label>
          Maximum runtime
          <select value={limit} onChange={(e) => change(e.target.value)}>
            <option value="">Any length</option>
            {[90, 120, 150, 180].map((t) => (
              <option value={t} key={t}>
                {t} minutes
              </option>
            ))}
          </select>
        </label>
        <label className="row">
          <input
            type="checkbox"
            checked={diverse}
            onChange={(e) => set(e.target.checked)}
          />
          Prefer different languages in ties
        </label>
      </fieldset>
      {run.error && <p role="alert">{run.error.message}</p>}
      {run.data && !run.data.results.length && (
        <p role="status">
          {run.data.status === "completed"
            ? "No matches. Try a longer runtime."
            : "Mission " +
              human(run.data.status) +
              ". See Activity for details."}
        </p>
      )}
      <button
        className="primary mt-6"
        disabled={run.isPending || !agents.length}
        onClick={() => run.mutate()}
      >
        <Sparkles />
        {run.isPending
          ? "Finding films…"
          : run.error
            ? "Retry mission"
            : "Find films"}
      </button>
    </>
  );
}

export function CheckIn({
  film,
  id,
  close,
}: {
  film?: Film;
  id?: string;
  close: () => void;
}) {
  const client = useQueryClient();
  const resumed = useQuery({
    queryKey: ["view", id],
    queryFn: () => api("viewings/" + id, viewing),
    enabled: !!id,
    staleTime: 0,
  });
  const [current, update] = useState<Viewing>();
  const view = current ?? resumed.data;
  const [status, setStatus] = useState("finished");
  const [rating, rate] = useState("");
  const [qid, ask] = useState("");
  const [choices, choose] = useState<string[]>([]);
  const [impact, feel] = useState("");
  const question = view?.remaining_questions.find(
    (q) => q.id === (qid || view.suggested_question_id),
  );
  const submission = useSubmission();
  function reset() {
    choose([]);
    feel("");
    ask("");
  }
  const save = useMutation({
    mutationFn: () => {
      if (!view)
        return api(
          "viewings",
          viewing,
          "POST",
          submission({
            tmdb_id: film?.tmdb_id,
            status,
            rating: rating ? Number(rating) : undefined,
          }),
        );
      return api(
        "viewings/" +
          view.id +
          "/answers/" +
          question!.id +
          "?expected_version=" +
          view.profile_version,
        viewing,
        "PUT",
        { choices, impact: impact || undefined },
      );
    },
    onSuccess: (v) => {
      update(v);
      reset();
      client.setQueryData(["view", v.id], v);
      for (const key of ["profile", "history"])
        client.invalidateQueries({ queryKey: [key] });
    },
  });
  function pick(value: string) {
    const solo = ["nothing", "none", "skip"];
    choose(
      question?.multiple && !solo.includes(value)
        ? toggle(
            choices.filter((c) => !solo.includes(c)),
            value,
          )
        : [value],
    );
  }
  if (id && !view)
    return resumed.error ? (
      <button onClick={() => resumed.refetch()}>
        Couldn’t load check-in. Retry
      </button>
    ) : (
      <p>Loading check-in…</p>
    );
  return (
    <>
      <h2>{film?.title ?? view?.title}</h2>
      <fieldset disabled={save.isPending}>
        {!view ? (
          <>
            <legend>How much did you watch?</legend>
            <div className="options">
              {Object.entries({
                finished: "Finished",
                stopped: "Stopped early",
                watching: "Still watching",
              }).map(([k, v]) => (
                <button
                  key={k}
                  aria-pressed={status === k}
                  onClick={() => setStatus(k)}
                >
                  {v}
                </button>
              ))}
            </div>
            <label>
              Rating (optional)
              <select value={rating} onChange={(e) => rate(e.target.value)}>
                <option value="">Unrated</option>
                {Array.from({ length: 19 }, (_, i) => 10 - i * 0.5).map((n) => (
                  <option key={n} value={n}>
                    {n} / 10
                  </option>
                ))}
              </select>
            </label>
          </>
        ) : (
          <>
            <p role="status">Viewing saved · {human(view.status)}</p>
            {question ? (
              <>
                <h3>{question.prompt}</h3>
                <div className="options">
                  {question.options.map((o) => (
                    <button
                      key={o}
                      aria-pressed={choices.includes(o)}
                      onClick={() => pick(o)}
                    >
                      {human(o)}
                    </button>
                  ))}
                </div>
                {question.ask_impact && (
                  <>
                    <h3>Did that affect your enjoyment?</h3>
                    <div className="options">
                      {["helped", "hurt", "mixed", "unsure"].map((o) => (
                        <button
                          key={o}
                          aria-pressed={impact === o}
                          onClick={() => feel(impact === o ? "" : o)}
                        >
                          {human(o)}
                        </button>
                      ))}
                    </div>
                  </>
                )}
              </>
            ) : (
              <>
                <h3>Check-in saved</h3>
                {view.learning.map((s, i) => (
                  <p key={i}>
                    {human(s.dimension)} · {human(s.reason)}
                  </p>
                ))}
              </>
            )}
            {!!view.remaining_questions.length && (
              <label>
                Choose another question
                <select
                  value={question?.id ?? ""}
                  onChange={(e) => {
                    reset();
                    ask(e.target.value);
                  }}
                >
                  <option value="">Optional questions</option>
                  {view.remaining_questions.map((q) => (
                    <option key={q.id} value={q.id}>
                      {q.prompt}
                    </option>
                  ))}
                </select>
              </label>
            )}
          </>
        )}
      </fieldset>
      {save.error && <p role="alert">{save.error.message}</p>}
      <div className="actions">
        {(!view || question) && (
          <button
            className="primary"
            disabled={save.isPending || (!!view && !choices.length)}
            onClick={() => save.mutate()}
          >
            {save.isPending ? "Saving…" : view ? "Save answer" : "Save viewing"}
          </button>
        )}
        <button className="secondary" disabled={save.isPending} onClick={close}>
          {view ? "Finish" : "Cancel"}
        </button>
      </div>
    </>
  );
}
