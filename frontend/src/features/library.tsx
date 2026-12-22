"use client";
import { useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowUpRight,
  ChevronLeft,
  ChevronRight,
  Plus,
  Search,
  Play,
  Pencil,
  RotateCcw,
  Clapperboard,
} from "lucide-react";
import { api } from "@/lib/api";
import { historySchema, savedPicks, statuses, type Entry } from "@/lib/library";
import type { Film } from "@/lib/films";
import { agentName } from "@/lib/discovery";

const tabs = ["Watchlist", "Saved picks", "History"] as const;
export type LibraryTab = (typeof tabs)[number];
const size = 12;
function stamp(iso: string) {
  return new Date(iso).toLocaleDateString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}
type Props = {
  tab: LibraryTab;
  select: (tab: LibraryTab) => void;
  bookmarks: Film[];
  poster: (film: Film) => ReactNode;
  search: () => void;
  manual: () => void;
  edit: (entry: Entry) => void;
  rewatch: (entry: Entry) => void;
  resume: (id: string) => void;
};
export function Library(props: Props) {
  const { tab, select, bookmarks, poster, search, manual } = props;
  return (
    <>
      <div className="library-heading">
        <h1>Library</h1>
        <div>
          <button className="link" onClick={manual}>
            <Pencil size={15} />
            Log by title
          </button>
          <button className="primary" onClick={search}>
            <Plus size={19} />
            Find a film
          </button>
        </div>
      </div>
      <div role="group" aria-label="Library section" className="library-tabs">
        {tabs.map((t) => (
          <button aria-pressed={t === tab} key={t} onClick={() => select(t)}>
            {t}
            {t === "Watchlist" && bookmarks.length > 0 && (
              <span>{bookmarks.length}</span>
            )}
          </button>
        ))}
      </div>
      <div key={tab} className="library-body">
        {tab === "Watchlist" ? (
          bookmarks.length ? (
            <>
              <p>Saved in this browser. Remove a bookmark anytime.</p>
              <div className="posters grid-list">
                {bookmarks.map((f) => (
                  <div key={f.tmdb_id}>{poster(f)}</div>
                ))}
              </div>
            </>
          ) : (
            <div className="shelf-intro">
              <h2>What’s on your list?</h2>
              <p>
                Add a film from Discover or search for a favorite. Bookmarks
                stay in this browser.
              </p>
              <button className="link" onClick={search}>
                Browse films <ArrowUpRight size={17} />
              </button>
            </div>
          )
        ) : tab === "Saved picks" ? (
          <Saved poster={poster} />
        ) : (
          <History {...props} />
        )}
      </div>
    </>
  );
}
function Pages({
  page,
  go,
  more,
}: {
  page: number;
  go: (n: number) => void;
  more: boolean;
}) {
  if (!page && !more) return null;
  return (
    <div className="library-pages">
      <button disabled={!page} onClick={() => go(page - 1)}>
        <ChevronLeft size={17} />
        Newer
      </button>
      <span>Page {page + 1}</span>
      <button disabled={!more} onClick={() => go(page + 1)}>
        Older
        <ChevronRight size={17} />
      </button>
    </div>
  );
}
function Progress({
  query,
}: {
  query: { isPending: boolean; error: Error | null; refetch: () => unknown };
}) {
  if (query.error)
    return (
      <p role="alert">
        {query.error.message}{" "}
        <button className="link" onClick={() => query.refetch()}>
          Retry
        </button>
      </p>
    );
  return query.isPending ? <p role="status">Loading…</p> : null;
}
function Saved({ poster }: Pick<Props, "poster">) {
  const [page, go] = useState(0);
  const query = useQuery({
    queryKey: ["saved-picks", page],
    queryFn: () =>
      api(
        "missions/saved?limit=" + (size + 1) + "&offset=" + page * size,
        savedPicks,
      ),
  });
  return (
    <>
      <p>
        Recommendations you saved, with the evidence from that run. Only the
        latest save per film appears here.
      </p>
      <Progress query={query} />
      {query.data?.length === 0 && (
        <h2>Choose Save pick on a recommendation to keep it here.</h2>
      )}
      <div className="posters grid-list">
        {query.data?.slice(0, size).map(({ card, saved_at }) => (
          <div key={card.tmdb_id}>
            {poster(card)}
            <small className="saved-by">
              {Object.keys(card.contributors).map(agentName).join(", ") ||
                "Filters only"}{" "}
              · {stamp(saved_at)}
            </small>
          </div>
        ))}
      </div>
      <Pages page={page} go={go} more={(query.data?.length ?? 0) > size} />
    </>
  );
}
function History({ resume, edit, rewatch, search }: Props) {
  const [page, go] = useState(0);
  const [title, find] = useState("");
  const [status, filter] = useState("");
  const params = new URLSearchParams({
    offset: String(page * size),
    limit: String(size + 1),
  });
  if (title) params.set("title", title);
  if (status) params.set("status", status);
  const query = useQuery({
    queryKey: ["history", params.toString()],
    queryFn: () => api("viewings?" + params, historySchema),
  });
  return (
    <>
      <form
        className="library-filter"
        onSubmit={(e) => {
          e.preventDefault();
          find(String(new FormData(e.currentTarget).get("title") ?? "").trim());
          go(0);
        }}
      >
        <input
          type="search"
          aria-label="Search history by title"
          name="title"
          placeholder="Search your history"
          maxLength={250}
          onChange={(e) => {
            if (!e.target.value) {
              find("");
              go(0);
            }
          }}
        />
        <button aria-label="Search history" className="secondary">
          <Search size={18} />
        </button>
        <select
          aria-label="Filter history by status"
          value={status}
          onChange={(e) => {
            filter(e.target.value);
            go(0);
          }}
        >
          <option value="">All viewings</option>
          {Object.entries(statuses).map(([key, label]) => (
            <option key={key} value={key}>
              {label}
            </option>
          ))}
        </select>
      </form>
      <Progress query={query} />
      {query.data?.length === 0 &&
        (status || title || page ? (
          <p>No matching viewings. Try another title or status.</p>
        ) : (
          <div className="shelf-intro">
            <h2>Start with a film you remember.</h2>
            <p>
              Log one you loved, then one you didn’t. You can skip any question
              or return to it later.
            </p>
            <button className="link" onClick={search}>
              Find your first film <ArrowUpRight size={17} />
            </button>
          </div>
        ))}
      {query.data?.slice(0, size).map((v) => (
        <div className="view-row" key={v.id}>
          <div className="view-date">
            <small>{v.watched_at ? "Watched" : "Logged"}</small>
            <time dateTime={v.watched_at ?? v.recorded_at}>
              {stamp(v.watched_at ?? v.recorded_at)}
            </time>
          </div>
          <div className="view-film">
            <strong>{v.title}</strong>
            <small>
              {statuses[v.status]} ·{" "}
              {v.tmdb_id ? "TMDB #" + v.tmdb_id : "Manual entry"}
            </small>
          </div>
          <span className="view-rating">
            {v.rating ? (
              <>
                {v.rating}
                <small>/10</small>
              </>
            ) : (
              "Unrated"
            )}
          </span>
          <div className="view-actions">
            <button
              className="link"
              aria-label={"Check-in for " + v.title}
              onClick={() => resume(v.id)}
            >
              {v.status === "watching" ? <Play /> : <Clapperboard />}Check-in
            </button>
            <button aria-label={"Edit " + v.title} onClick={() => edit(v)}>
              <Pencil />
              Edit
            </button>
            <button
              aria-label={"Rewatch " + v.title}
              onClick={() => rewatch(v)}
            >
              <RotateCcw />
              Rewatch
            </button>
          </div>
        </div>
      ))}
      <Pages page={page} go={go} more={(query.data?.length ?? 0) > size} />
    </>
  );
}
