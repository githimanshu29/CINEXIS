"use client";
import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, viewing, type Viewing } from "@/lib/api";
import { human, toggle, type Film } from "@/lib/films";

// A retry of the same submission keeps its UUID even when the response was lost.
export function useSubmission() {
  const ref = useRef({ key: "", id: "" });
  return (input: object) => {
    const key = JSON.stringify(input);
    if (ref.current.key !== key) ref.current = { key, id: crypto.randomUUID() };
    return { ...input, id: ref.current.id };
  };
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
      for (const key of ["profile", "history", "discover"])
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
