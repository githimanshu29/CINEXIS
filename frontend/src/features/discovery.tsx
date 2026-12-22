"use client";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeftRight,
  LibraryBig,
  Check,
  EyeOff,
  RefreshCw,
  TrendingUp,
  Clapperboard,
  TriangleAlert,
} from "lucide-react";
import { api } from "@/lib/api";
import {
  agentName,
  discovery,
  feedStatus,
  countReasons,
  fitLabel,
  receipt,
  mission,
  published,
  reasons,
  type Home,
  type Shelf,
  type PickCard,
  type Card,
  type Signal,
  type Reason,
} from "@/lib/discovery";
import { human } from "@/lib/films";

type Source = keyof Home | "curated";
const key = ["discover"];
function editShelves(home: Home | undefined, change: (s: Shelf) => Shelf) {
  if (!home) return;
  return {
    manual: home.manual && change(home.manual),
    scheduled: home.scheduled && change(home.scheduled),
  };
}

export function useDiscovery(active: boolean) {
  const client = useQueryClient();
  const [selected, choose] = useState<Source>();
  const query = useQuery({
    queryKey: key,
    queryFn: () => api("missions/discover", discovery),
    enabled: active,
    refetchOnWindowFocus: true,
  });
  const { manual, scheduled } = query.data ?? {};
  const latest: Source =
    scheduled &&
    (!manual ||
      Date.parse(scheduled.completed_at!) > Date.parse(manual.completed_at!))
      ? "scheduled"
      : manual
        ? "manual"
        : "curated";
  const source = selected ?? latest;
  const result = source === "curated" ? null : query.data?.[source];
  function publish(s: Shelf) {
    void client.cancelQueries({ queryKey: key });
    client.setQueryData<Home>(key, (home) => ({
      manual: s,
      scheduled: home?.scheduled ?? null,
    }));
    choose("manual");
  }
  return { source, result, choose, query, publish };
}

export function ShelfPicker({
  state,
}: {
  state: ReturnType<typeof useDiscovery>;
}) {
  const { source, choose, query } = state;
  if (!query.data?.manual && !query.data?.scheduled)
    return query.error ? (
      <small className="connection">
        Saved missions unavailable. Showing the local collection.{" "}
        <button className="link" onClick={() => query.refetch()}>
          Retry
        </button>
      </small>
    ) : null;
  return (
    <div className="shelf-switch" role="group" aria-label="Discovery source">
      {(["manual", "scheduled", "curated"] as const).map((s) =>
        s === "curated" || query.data?.[s] ? (
          <button key={s} aria-pressed={s === source} onClick={() => choose(s)}>
            {s === "manual"
              ? "Manual"
              : s === "scheduled"
                ? "Automatic"
                : "Curated"}
          </button>
        ) : null,
      )}
      <button
        aria-label="Refresh shortlist"
        className="refresh"
        onClick={() => query.refetch()}
        disabled={query.isFetching}
      >
        <RefreshCw size={16} />
      </button>
      {query.error && (
        <small role="alert">
          Refresh failed. Showing the last loaded picks.
        </small>
      )}
    </div>
  );
}
function stamp(iso?: string | null) {
  return iso
    ? new Date(iso).toLocaleString(undefined, {
        month: "short",
        day: "numeric",
        hour: "numeric",
        minute: "2-digit",
      })
    : "";
}
function Feeds({
  signals,
  matched = false,
}: {
  signals: Signal[];
  matched?: boolean;
}) {
  const [now, tick] = useState(() => Date.now());
  useEffect(() => {
    if (!signals.length) return;
    const timer = setInterval(() => tick(Date.now()), 30000);
    return () => clearInterval(timer);
  }, [signals.length]);
  return signals.map((s) => {
    const status = feedStatus(s, now);
    if (matched && status !== "available") return null;
    const label =
      s.feed === "trending" ? "Trending worldwide" : "In cinemas · " + s.region;
    return (
      <span className="feed" key={s.feed}>
        {s.feed === "trending" ? (
          <TrendingUp size={14} />
        ) : (
          <Clapperboard size={14} />
        )}
        {status === "available"
          ? label
          : (s.feed === "trending" ? "Trending" : "Now playing") +
            " feed " +
            status}
        {!matched && s.retrieved_at && " · " + stamp(s.retrieved_at)}
      </span>
    );
  });
}
export function Summary({ s }: { s: Shelf }) {
  const counts = countReasons(s.rejected);
  const short = s.results.length + s.hidden_count < s.limit;
  return (
    <div className="summary">
      <p>
        {s.results.length} of {s.limit} films ·{" "}
        {s.selected_agents.map(agentName).join(", ") || "Filters only"}
        {s.completed_at && " · " + stamp(s.completed_at)}
      </p>
      {s.context_status === "active" && (
        <small>Temporary taste was active when ranked.</small>
      )}
      {s.context_status === "expired" && (
        <small>Temporary taste expired before ranking.</small>
      )}
      {s.signals.length > 0 && (
        <div className="feed-row">
          <Feeds signals={s.signals} />
        </div>
      )}
      {!!s.hidden_count && (
        <small>{s.hidden_count} hidden after logging or dismissal.</small>
      )}
      {short && (
        <small role="status">
          {s.results.length
            ? "Fewer verified matches than requested."
            : "No further verified matches."}{" "}
          {counts
            ? "Rejected candidates · " + counts + ". "
            : "The catalogue returned too few eligible films. "}
          Try widening your filters.
        </small>
      )}
      {!s.results.length && !short && (
        <p>All picks are hidden. Tune picks to start another mission.</p>
      )}
    </div>
  );
}

// The browser can observe exposure, never attention. Do not count prefetched or covered cards.
function useImpression(c: PickCard, covered: boolean) {
  const ref = useRef<HTMLDivElement>(null);
  const client = useQueryClient();
  const { mission_id, tmdb_id, position, shown } = c;
  const write = useMutation({
    mutationFn: () =>
      api("missions/" + mission_id + "/events", receipt, "POST", {
        tmdb_id,
        kind: "shown",
        position,
      }),
    onSuccess: () =>
      client.setQueryData<Home>(key, (home) =>
        editShelves(home, (s) => ({
          ...s,
          results: s.results.map((p) =>
            p.mission_id === mission_id && p.tmdb_id === tmdb_id
              ? { ...p, shown: true }
              : p,
          ),
        })),
      ),
  });
  const { mutate, isIdle } = write;
  useEffect(() => {
    const node = ref.current;
    if (
      !node ||
      covered ||
      shown ||
      !isIdle ||
      !("IntersectionObserver" in window)
    )
      return;
    let visible = false,
      timer: number | undefined;
    function arm() {
      window.clearTimeout(timer);
      if (visible && !document.hidden)
        timer = window.setTimeout(() => {
          if (
            !document.hidden &&
            !document.querySelector("dialog[open]") &&
            node?.isConnected
          )
            mutate();
        }, 500);
    }
    const observer = new IntersectionObserver(
      (entries) => {
        visible = entries[entries.length - 1].intersectionRatio >= 0.5;
        arm();
      },
      {
        threshold: 0.5,
        rootMargin: matchMedia("(max-width:900px)").matches
          ? "0px 0px -76px"
          : "0px",
      },
    );
    observer.observe(node);
    document.addEventListener("visibilitychange", arm);
    return () => {
      observer.disconnect();
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", arm);
    };
  }, [covered, shown, isIdle, mutate]);
  return { ref, write };
}

export function Recommendation({
  root,
  card: c,
  covered,
  children,
}: {
  root: string;
  card: PickCard;
  covered: boolean;
  children: ReactNode;
}) {
  const client = useQueryClient();
  const { ref, write } = useImpression(c, covered);
  const [dismiss, setDismiss] = useState(false);
  const [reason, pick] = useState<Reason>("wrong_mood");
  const attempt = useRef("");
  const keep = useMutation({
    mutationFn: () =>
      api("missions/" + c.mission_id + "/events", receipt, "POST", {
        kind: "saved",
        tmdb_id: c.tmdb_id,
      }),
    onSuccess: () => {
      void client.cancelQueries({ queryKey: key });
      client.setQueryData<Home>(key, (home) =>
        editShelves(home, (s) => ({
          ...s,
          results: s.results.map((p) =>
            p.mission_id === c.mission_id && p.tmdb_id === c.tmdb_id
              ? { ...p, saved: true }
              : p,
          ),
        })),
      );
      void client.invalidateQueries({ queryKey: ["saved-picks"] });
    },
  });
  const hide = useMutation({
    mutationFn: (reason: Reason) =>
      api("missions/" + c.mission_id + "/events", receipt, "POST", {
        tmdb_id: c.tmdb_id,
        kind: "dismissed",
        reason,
      }),
    onSuccess: (_, reason) => {
      void client.cancelQueries({ queryKey: key });
      client.setQueryData<Home>(key, (home) =>
        editShelves(home, (s) => {
          const results = s.results.filter(
            (p) =>
              p.tmdb_id !== c.tmdb_id ||
              (p.mission_id !== c.mission_id &&
                ["wrong_mood", "unavailable"].includes(reason)),
          );
          return {
            ...s,
            results,
            hidden_count: s.hidden_count + s.results.length - results.length,
          };
        }),
      );
    },
  });
  const swap = useMutation({
    mutationFn: () => {
      attempt.current ||= crypto.randomUUID();
      return api("missions/" + root + "/replacement", mission, "POST", {
        id: attempt.current,
        replace_tmdb_id: c.tmdb_id,
      });
    },
    onSuccess: (r) => {
      attempt.current = "";
      client.invalidateQueries({ queryKey: ["runs"] });
      if (r.status !== "completed" || !r.results.length) return;
      const fresh = published(r, 1).results[0];
      void client.cancelQueries({ queryKey: key });
      client.setQueryData<Home>(key, (home) =>
        editShelves(home, (s) =>
          s.id !== root
            ? s
            : {
                ...s,
                results: s.results.map((p) =>
                  p.tmdb_id === c.tmdb_id
                    ? { ...fresh, position: p.position }
                    : p,
                ),
              },
        ),
      );
    },
  });
  const busy = swap.isPending || hide.isPending || keep.isPending;
  const sources = Object.keys(c.contributors).map(agentName);
  return (
    <div className="recommendation">
      <div ref={ref}>{children}</div>
      <div className="reasons">
        <b>
          {fitLabel(c)} · {Math.round((c.coverage ?? 0) * 100)}% coverage
        </b>
        <small>{sources.join(", ") || "Catalogue filters"}</small>
        <Feeds signals={c.signals} matched />
        {c.caution && <small className="caution">{c.caution}</small>}
      </div>
      {c.saved ? (
        <small className="keep-pick" role="status">
          <Check />
          In Saved picks
        </small>
      ) : (
        <button
          className="keep-pick"
          disabled={busy}
          aria-label={"Save pick " + c.title}
          title="Keep a permanent record in Library, under Saved picks"
          onClick={() => keep.mutate()}
        >
          <LibraryBig />
          {keep.isPending ? "Saving?" : keep.error ? "Retry save" : "Save pick"}
        </button>
      )}
      {keep.error && <small role="alert">{keep.error.message}</small>}
      {dismiss ? (
        <div className="dismissal">
          <label>
            Why hide this film?
            <select
              value={reason}
              disabled={busy}
              onChange={(e) => pick(e.target.value as Reason)}
            >
              {Object.entries(reasons).map(([id, label]) => (
                <option key={id} value={id}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <small>
            {reason === "already_seen" || reason === "never_show_again"
              ? "Exclude from future missions permanently. Your history and the curated collection stay unchanged."
              : "Hide only from this mission."}
          </small>
          <div className="film-actions">
            <button disabled={busy} onClick={() => hide.mutate(reason)}>
              Confirm
            </button>
            <button
              disabled={busy}
              onClick={() => {
                setDismiss(false);
                hide.reset();
              }}
            >
              Cancel
            </button>
          </div>
        </div>
      ) : (
        <div className="film-actions">
          <button
            disabled={busy}
            aria-label={"Replace " + c.title}
            onClick={() => swap.mutate()}
          >
            <ArrowLeftRight />
            {swap.isPending ? "Finding…" : "Replace"}
          </button>
          <button
            disabled={busy}
            aria-label={"Dismiss " + c.title}
            onClick={() => setDismiss(true)}
          >
            <EyeOff />
            Dismiss
          </button>
        </div>
      )}
      {write.error && (
        <small role="alert">
          Display not recorded.{" "}
          <button className="link" onClick={() => write.reset()}>
            Retry
          </button>
        </small>
      )}
      {(hide.error || swap.error) && (
        <small role="alert">{(hide.error ?? swap.error)?.message}</small>
      )}
      {swap.data && !swap.data.results.length && (
        <small role="status">
          {swap.data.status === "completed"
            ? "No verified alternative."
            : "Replacement " + human(swap.data.status) + "."}{" "}
          Kept your original pick.
        </small>
      )}
    </div>
  );
}

export function Evidence({ card: c }: { card: Card }) {
  const mismatch = c.contributions
    .filter((t) => t.compatibility < 1)
    .sort(
      (a, b) =>
        b.weight * (1 - b.compatibility) - a.weight * (1 - a.compatibility),
    )[0];
  const keys = Object.keys(c.contributors);
  const comparison = c.recognition;
  return (
    <div className="evidence">
      <h3>Why this film</h3>
      <p>{c.explanation?.replaceAll("_", " ")}</p>
      <b>
        {fitLabel(c)} · Evidence coverage {Math.round((c.coverage ?? 0) * 100)}%
      </b>
      <small>
        {keys.length
          ? "Nominated by " + keys.map(agentName).join(", ")
          : "Direct catalogue match"}
      </small>
      {comparison && (
        <p>
          {comparison.votes} votes compared with a median of{" "}
          {comparison.median_votes} across {comparison.pool_size} inspected
          films.
        </p>
      )}
      {Object.entries(c.sci_fi_signals).map(([topic, words]) => (
        <small key={topic}>
          {human(topic)} · {words.join(", ")}
        </small>
      ))}
      {c.contributions.map((t) => (
        <div className="term" key={t.dimension}>
          <span>
            {human(t.dimension)}
            <small>
              {human(t.preference_status)}
              {t.has_contradiction ? " · Conflicting answers" : ""}
            </small>
          </span>
          <b>{Math.round(t.compatibility * 100)}% match</b>
        </div>
      ))}
      {(mismatch || c.caution) && (
        <div className="warning">
          <TriangleAlert size={16} />
          <span>
            {mismatch &&
              "Possible mismatch · " + human(mismatch.dimension) + ". "}
            {c.caution}
          </span>
        </div>
      )}
      {(c.unknown.length > 0 ||
        !!c.evidence?.length ||
        !!Object.keys(c.skipped).length) && (
        <details>
          <summary>Missing data and sources</summary>
          {c.unknown.length > 0 && (
            <p>
              Unverified film attributes · {c.unknown.map(human).join(", ")}
            </p>
          )}
          {Object.entries(c.skipped).map(([dim, r]) => (
            <small key={dim}>
              {human(dim)} · {human(r)}
            </small>
          ))}
          {!!c.evidence?.length && (
            <p>Catalogue references · {c.evidence.join(", ")}</p>
          )}
        </details>
      )}
    </div>
  );
}
