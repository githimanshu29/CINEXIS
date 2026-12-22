"use client";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, viewing, type Viewing } from "@/lib/api";
import { LogViewing } from "./log-viewing";
import type { Entry } from "@/lib/library";
import { human, toggle, type Film } from "@/lib/films";

export function CheckIn({
  film,
  edit,
  rewatch,
  id,
  close,
}: {
  film?: Film;
  edit?: Entry;
  rewatch?: Entry;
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
  const [qid, ask] = useState("");
  const [choices, choose] = useState<string[]>([]);
  const [impact, feel] = useState("");
  const question = view?.remaining_questions.find(
    (q) => q.id === (qid || view.suggested_question_id),
  );

  function reset() {
    choose([]);
    feel("");
    ask("");
  }
  const save = useMutation({
    mutationFn: () => {
      if (!view) throw new Error("Reopen this viewing.");
      if (view.check_in_dismissed)
        return api("viewings/" + view.id, viewing, "PATCH", {
          revision: view.revision,
          check_in_dismissed: false,
        });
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
  if (!view)
    return (
      <LogViewing
        film={film}
        rewatch={rewatch}
        edit={edit}
        close={close}
        done={update}
      />
    );
  return (
    <>
      <h2>{view.title}</h2>
      <fieldset disabled={save.isPending}>
        {view.check_in_dismissed ? (
          <p>Check-in closed. Reopen it to answer more questions.</p>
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
        {(view.check_in_dismissed || question) && (
          <button
            className="primary"
            disabled={
              save.isPending || (!view.check_in_dismissed && !choices.length)
            }
            onClick={() => save.mutate()}
          >
            {save.isPending
              ? "Saving…"
              : view.check_in_dismissed
                ? "Reopen check-in"
                : "Save answer"}
          </button>
        )}
        <button className="secondary" disabled={save.isPending} onClick={close}>
          Finish
        </button>
      </div>
    </>
  );
}
