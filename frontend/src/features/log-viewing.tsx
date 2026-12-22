"use client";
import { useSubmission } from "./use-submission";
import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, viewing, type Viewing } from "@/lib/api";
import {
  AnswerReview,
  correction,
  localMinute,
  watchTime,
  statuses,
  type Entry,
} from "@/lib/library";
import { human, type Film } from "@/lib/films";

export function LogViewing({
  film,
  edit,
  rewatch,
  close,
  done,
}: {
  film?: Film;
  edit?: Entry;
  rewatch?: Entry;
  close: () => void;
  done: (v: Viewing) => void;
}) {
  const [confirmed, setConfirmed] = useState(false);
  const [status, setStatus] = useState<Entry["status"]>(
    edit?.status ?? "finished",
  );
  const [rating, rate] = useState(String(edit?.rating ?? ""));
  const [time, setTime] = useState(localMinute(edit?.watched_at));
  const [manual, setTitle] = useState("");
  const source = edit ?? rewatch ?? film;
  const title = source?.title ?? manual.trim();
  const client = useQueryClient();
  const submission = useSubmission();
  const save = useMutation({
    mutationFn: (approvedVersion?: number) => {
      const value = rating ? Number(rating) : null;
      if (edit) {
        const body = correction(edit, { status, rating: value, time });
        return api("viewings/" + edit.id, viewing, "PATCH", {
          ...body,
          confirmed_removal_at_version: approvedVersion,
        });
      }
      const payload = {
        ...(source?.tmdb_id ? { tmdb_id: source.tmdb_id } : { title }),
        status,
        rating: value ?? undefined,
        watched_at: watchTime(time) ?? undefined,
      };
      return api("viewings", viewing, "POST", submission(payload));
    },
    onSuccess: (v) => {
      client.setQueryData(["view", v.id], v);
      for (const key of ["profile", "history", "discover"])
        void client.invalidateQueries({ queryKey: [key] });
    },
    onError: () => {
      setConfirmed(false);
      if (edit) void client.invalidateQueries({ queryKey: ["history"] });
    },
  });
  const review = save.error instanceof AnswerReview ? save.error.detail : null;
  const unchanged =
    edit &&
    status === edit.status &&
    rating === String(edit.rating ?? "") &&
    time === localMinute(edit.watched_at);
  return (
    <form
      className="viewing-editor"
      onSubmit={(e) => {
        e.preventDefault();
        if (!save.isPending && title && !unchanged && (!review || confirmed))
          save.mutate(review?.profile_version, { onSuccess: done });
      }}
    >
      <h2>{source?.title ?? "Log by title"}</h2>
      {edit && (
        <p>
          Editing this viewing only. We flag any answers that conflict with the
          new status.
        </p>
      )}
      {rewatch && (
        <p>
          A rewatch creates a new entry. Your earlier rating and answers stay
          intact.
        </p>
      )}
      {!source && (
        <p>
          Use this for films missing from the catalogue. A title alone won’t
          link to TMDB or exclude a recommendation.
        </p>
      )}
      <fieldset
        disabled={save.isPending}
        onChange={() => {
          if (save.error) save.reset();
          setConfirmed(false);
        }}
      >
        {!source && (
          <label>
            Film title
            <input
              required
              maxLength={250}
              type="text"
              value={manual}
              onChange={(e) => setTitle(e.target.value)}
            />
          </label>
        )}
        <h3>How much did you watch?</h3>
        <div className="options">
          {(Object.keys(statuses) as Entry["status"][]).map((k) => (
            <button
              key={k}
              type="button"
              aria-pressed={status === k}
              onClick={() => {
                setStatus(k);
                save.reset();
                setConfirmed(false);
              }}
            >
              {statuses[k]}
            </button>
          ))}
        </div>
        <div className="viewing-fields">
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
          <label>
            Watched at (optional)
            <input
              type="datetime-local"
              min="1880-01-01T00:00"
              max={localMinute(new Date().toISOString())}
              value={time}
              onChange={(e) => setTime(e.target.value)}
            />
          </label>
        </div>
        <small>Use your local time. Leave it blank if you’re unsure.</small>
      </fieldset>
      {review ? (
        <div className="answer-review">
          <p role="alert">
            Changing the status to {statuses[status].toLowerCase()} will
            permanently remove these answers and their notes.
          </p>
          <ul>
            {review.questions.map((q) => (
              <li key={q}>{human(q)}</li>
            ))}
          </ul>
          <label className="row">
            <input
              type="checkbox"
              checked={confirmed}
              onChange={(e) => setConfirmed(e.target.checked)}
            />
            Remove the listed answers and update my profile
          </label>
        </div>
      ) : (
        save.error && <p role="alert">{save.error.message}</p>
      )}
      <div className="actions">
        <button
          className="primary"
          disabled={
            save.isPending || !title || unchanged || (!!review && !confirmed)
          }
        >
          {save.isPending
            ? "Saving…"
            : review
              ? "Remove answers and save"
              : edit
                ? "Save changes"
                : rewatch
                  ? "Save rewatch"
                  : "Save viewing"}
        </button>
        <button
          type="button"
          className="secondary"
          disabled={save.isPending}
          onClick={close}
        >
          Cancel
        </button>
      </div>
    </form>
  );
}
