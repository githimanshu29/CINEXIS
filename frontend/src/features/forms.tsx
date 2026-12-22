"use client";
import { useState, useRef, useEffect } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Check,
  ChevronRight,
  ChevronLeft,
  Pencil,
  Trash2,
  CircleCheck,
  Film as Frame,
  ArrowRight,
} from "lucide-react";
import { api, viewing, type Viewing } from "@/lib/api";
import { type Answer, type Question, type Saved } from "@/lib/check-in";
import { human, type Film } from "@/lib/films";
import { statuses, type Entry } from "@/lib/library";
import { LogViewing } from "./log-viewing";
import { AnswerEditor, Memory } from "./reflection";

export function CheckIn({
  film,
  edit,
  rewatch,
  review = false,
  id,
  close,
}: {
  film?: Film;
  edit?: Entry;
  rewatch?: Entry;
  review?: boolean;
  id?: string;
  close: () => void;
}) {
  const [created, setCreated] = useState<Viewing>();
  const resumed = useQuery({
    queryKey: ["view", id],
    queryFn: () => api("viewings/" + id, viewing),
    enabled: !!id,
    staleTime: 0,
  });
  if (id && resumed.error)
    return (
      <button onClick={() => resumed.refetch()}>
        Couldn’t load check-in. Retry
      </button>
    );
  if (id && resumed.isFetching) return <p role="status">Loading check-in…</p>;
  const initial = created ?? resumed.data;
  if (initial)
    return <Session initial={initial} close={close} review={review} />;
  if (id) return <p role="status">Loading check-in…</p>;
  return (
    <LogViewing
      film={film}
      rewatch={rewatch}
      edit={edit}
      close={close}
      done={setCreated}
    />
  );
}

type Panel = "guided" | "summary" | "topics" | "review";
type Action =
  | { kind: "save"; question: string; data: Answer }
  | { kind: "delete"; question: string }
  | { kind: "dismiss" | "reopen" | "reload" };

function Session({
  initial,
  close,
  review,
}: {
  initial: Viewing;
  close: () => void;
  review: boolean;
}) {
  const client = useQueryClient();
  const [view, update] = useState(initial);
  const [baseline, resetBaseline] = useState(initial.preference_summary);
  const [panel, setPanel] = useState<Panel>(
    review && initial.answers.length && !initial.check_in_dismissed
      ? "review"
      : "guided",
  );
  const [selected, select] = useState("");
  const [remove, setRemove] = useState("");
  const [notice, show] = useState("");
  const [reloadKey, reload] = useState(0);
  const heading = useRef<HTMLHeadingElement>(null);
  const path = "viewings/" + view.id;
  const dismissed = view.check_in_dismissed;
  const active =
    selected || (panel === "guided" ? view.suggested_question_id : null);
  const question =
    !dismissed && active
      ? [...view.remaining_questions, ...view.answered_questions].find(
          (q) => q.id === active,
        )
      : undefined;
  const prior = view.answers.find((a) => a.question_id === active);
  const home = !question && (panel === "guided" || panel === "summary");
  useEffect(() => {
    const node = heading.current;
    node?.closest("dialog")?.scrollTo(0, 0);
    node?.focus({ preventScroll: true });
  }, [active, panel, dismissed]);
  function go(next: Panel, id = "") {
    write.reset();
    select(id);
    setRemove("");
    setPanel(next);
    show("");
  }
  const write = useMutation({
    mutationFn: (action: Action) => {
      if (action.kind === "reload") return api(path, viewing);
      if (action.kind === "save" || action.kind === "delete") {
        const url =
          path +
          "/answers/" +
          action.question +
          "?expected_version=" +
          view.profile_version;
        return action.kind === "save"
          ? api(url, viewing, "PUT", action.data)
          : api(url, viewing, "DELETE");
      }
      return api(path, viewing, "PATCH", {
        revision: view.revision,
        check_in_dismissed: action.kind === "dismiss",
      });
    },
    onSuccess: (next, action) => {
      client.setQueryData(["view", next.id], next);
      for (const key of ["profile", "history", "discover"])
        void client.invalidateQueries({ queryKey: [key] });
      update(next);
      select("");
      setRemove("");
      if (action.kind === "reload") {
        resetBaseline(next.preference_summary);
        reload((i) => i + 1);
      }
      const guided =
        action.kind === "reopen" ||
        action.kind === "reload" ||
        (action.kind === "save" && panel === "guided");
      setPanel(guided ? "guided" : "summary");
      show(
        {
          save: prior ? "Answer updated" : "Answer saved",
          delete: "Answer removed",
          reload: "Latest answers loaded",
          dismiss: "",
          reopen: "Check-in reopened",
        }[action.kind],
      );
    },
  });
  const busy = write.isPending;
  return (
    <section className="check-in">
      <div className="check-meta">
        <Frame size={16} /> {statuses[view.status]} <span>·</span>{" "}
        {view.answers.length} {view.answers.length === 1 ? "answer" : "answers"}
      </div>
      <h2 ref={heading} tabIndex={-1}>
        {view.title}
      </h2>
      {notice && (
        <small role="status" className="receipt">
          <CircleCheck size={15} />
          {notice}
        </small>
      )}
      <fieldset
        disabled={busy}
        className="check-stage"
        key={reloadKey + ":" + (active ?? panel)}
      >
        {dismissed ? (
          <>
            <h3>Check-in closed</h3>
            <p>
              Your saved answers are still here. Reopen to continue or make
              changes.
            </p>
            <button
              className="primary"
              onClick={() => write.mutate({ kind: "reopen" })}
            >
              Reopen check-in
            </button>
          </>
        ) : question ? (
          <AnswerEditor
            question={question}
            saved={prior}
            guided={panel === "guided"}
            count={view.answers.length}
            submit={(data) =>
              write.mutate({ kind: "save", question: question.id, data })
            }
            back={() => go(panel === "guided" ? "summary" : panel)}
            busy={busy}
          />
        ) : panel === "topics" ? (
          <Topics
            questions={view.remaining_questions}
            select={(id) => go("topics", id)}
          />
        ) : panel === "review" ? (
          <Review
            view={view}
            edit={(id) => go("review", id)}
            remove={remove}
            select={setRemove}
            confirm={() => write.mutate({ kind: "delete", question: remove })}
          />
        ) : (
          <>
            <h3>{view.answers.length ? "Check-in saved" : "Viewing saved"}</h3>
            <Memory view={view} before={baseline} />
            {view.suggested_question_id && (
              <button className="link continue" onClick={() => go("guided")}>
                Continue check-in <ArrowRight size={16} />
              </button>
            )}
          </>
        )}
      </fieldset>
      {write.error && (
        <div role="alert">
          {write.error.message}{" "}
          <button
            className="link"
            onClick={() => write.mutate({ kind: "reload" })}
          >
            Discard draft and reload
          </button>
        </div>
      )}
      <div className="check-footer">
        {!dismissed && (
          <>
            {!home && (
              <button disabled={busy} onClick={() => go("summary")}>
                <ChevronLeft />
                Summary
              </button>
            )}
            {panel !== "topics" && view.remaining_questions.length > 0 && (
              <button disabled={busy} onClick={() => go("topics")}>
                Tell me more
              </button>
            )}
            {panel !== "review" && view.answers.length > 0 && (
              <button disabled={busy} onClick={() => go("review")}>
                Review answers
              </button>
            )}
          </>
        )}
        <button disabled={busy} className="secondary" onClick={close}>
          Finish
        </button>
      </div>
      {!dismissed && home && (
        <button
          disabled={busy}
          className="dismiss-check"
          onClick={() => write.mutate({ kind: "dismiss" })}
        >
          Dismiss questions for this viewing
        </button>
      )}
    </section>
  );
}

function Topics({
  questions,
  select,
}: {
  questions: Question[];
  select: (id: string) => void;
}) {
  const groups = [
    ["Moments", questions.filter((q) => q.accepts_scene)],
    [
      "Your experience",
      questions.filter(
        (q) => !q.accepts_scene && !q.options.includes("depends"),
      ),
    ],
    [
      "For similar films",
      questions.filter((q) => q.options.includes("depends")),
    ],
  ] as const;
  return (
    <div className="topics">
      <h3>What would you like to explore?</h3>
      <p>Pick any question. You can stop after one.</p>
      {groups.map(
        ([label, items]) =>
          items.length > 0 && (
            <div key={label}>
              <h4>{label}</h4>
              {items.map((q) => (
                <button key={q.id} onClick={() => select(q.id)}>
                  {q.prompt}
                  <ChevronRight size={17} />
                </button>
              ))}
            </div>
          ),
      )}
    </div>
  );
}
function Review({
  view,
  edit,
  remove,
  select,
  confirm,
}: {
  view: Viewing;
  edit: (id: string) => void;
  remove: string;
  select: (id: string) => void;
  confirm: () => void;
}) {
  return (
    <div className="answer-list">
      <h3>Saved answers</h3>
      {view.answers.map((a: Saved) => {
        const id = a.question_id,
          q = view.answered_questions.find((v) => v.id === id);
        return (
          <div className="saved-answer" key={id}>
            <small>{q?.prompt ?? human(id)}</small>
            <strong>{a.choices.map(human).join(" · ")}</strong>
            {a.impact && <small>Impact · {human(a.impact)}</small>}
            {a.minute != null && <small>Minute {a.minute}</small>}
            {a.scene_cue && <p>{a.scene_cue}</p>}
            {remove === id ? (
              <div
                className="confirm-answer"
                role="group"
                aria-label="Confirm removal"
              >
                <p>
                  Remove this answer, its private details and its contribution
                  to your taste profile?
                </p>
                <button onClick={confirm} className="link">
                  <Check size={15} />
                  Confirm removal
                </button>
                <button onClick={() => select("")}>Cancel</button>
              </div>
            ) : (
              <>
                {q && (
                  <button
                    aria-label={"Edit " + human(id)}
                    onClick={() => edit(id)}
                  >
                    <Pencil size={15} />
                    Edit
                  </button>
                )}
                <button
                  aria-label={"Remove " + human(id)}
                  onClick={() => select(id)}
                >
                  <Trash2 size={15} />
                  Remove
                </button>
              </>
            )}
          </div>
        );
      })}
    </div>
  );
}
