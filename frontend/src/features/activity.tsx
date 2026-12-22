"use client";
import { useState, type ReactNode } from "react";
import {
  useQuery,
  useQueryClient,
  useMutation,
  useIsFetching,
} from "@tanstack/react-query";
import {
  ChevronRight,
  ChevronLeft,
  RefreshCw,
  Clapperboard,
  Timer,
  CalendarClock,
} from "lucide-react";
import { api } from "@/lib/api";
import {
  daily,
  runs,
  status,
  report,
  participation,
  canCancel,
  type ScheduleUpdate,
} from "@/lib/activity";
import { agentName, countReasons, type Card } from "@/lib/discovery";
import { human } from "@/lib/films";
import { SchedulePanel, refreshActivity } from "./schedule";

type Select = (id: string) => void;
function Pending({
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
export function ActivityPage({
  select,
  edit,
}: {
  select: Select;
  edit: (s: ScheduleUpdate) => void;
}) {
  const client = useQueryClient();
  const refreshing = useIsFetching({
    predicate: (q) =>
      ["runs", "schedule", "daily"].includes(String(q.queryKey[0])),
  });
  return (
    <div className="activity-page">
      <div className="activity-line activity-title">
        <h1>Activity</h1>
        <button
          aria-label="Refresh activity"
          disabled={!!refreshing}
          onClick={() => refreshActivity(client)}
        >
          <RefreshCw size={16} />
          Refresh
        </button>
      </div>
      <div className="activity-grid">
        <Daily />
        <SchedulePanel select={select} edit={edit} />
        <History select={select} />
      </div>
    </div>
  );
}
function Daily() {
  const [day, pick] = useState("");
  const query = useQuery({
    queryKey: ["daily", day],
    queryFn: () => api("activity/daily" + (day ? "?day=" + day : ""), daily),
    staleTime: 0,
    refetchInterval: day ? false : 60000,
    refetchOnWindowFocus: true,
  });
  const d = query.data;
  return (
    <section className="daily" aria-label="Daily report">
      <div className="activity-line">
        <h2>{day ? "Daily report" : "Today"}</h2>
        <div className="day-picker">
          {day && (
            <button className="link" onClick={() => pick("")}>
              Today
            </button>
          )}
          <input
            type="date"
            aria-label="Report date"
            min="0002-01-01"
            max="9998-12-31"
            value={day || d?.day || ""}
            onChange={(e) => pick(e.target.value)}
          />
        </div>
      </div>
      <Pending query={query} />
      {d && (
        <>
          <div className="day-totals">
            {[
              [d.manual + d.scheduled, "Missions"],
              [d.published_cards, "Picks published"],
              [d.distinct_films, "Distinct films"],
              [d.shown, "Shown"],
            ].map(([v, label]) => (
              <div key={label}>
                <strong>{v}</strong>
                <small>{label}</small>
              </div>
            ))}
          </div>
          <div className="day-stats">
            {d.manual} manual · {d.scheduled} automatic · {d.catalogue_calls}{" "}
            catalogue calls
          </div>
          <details>
            <summary>Daily breakdown</summary>
            <p>
              {d.timezone} · {d.attempts} attempts across missions started on
              this date. Totals reflect their current state.
            </p>
            {Object.entries(d.statuses).map(([s, n]) => (
              <span key={s}>
                {human(s)} {n}{" "}
              </span>
            ))}
            <h3>Specialist activity</h3>
            {Object.keys(d.agent_runs).length ? (
              Object.entries(d.agent_runs).map(([a, n]) => (
                <div className="activity-line" key={a}>
                  {agentName(a)}
                  <span>
                    {n} {n === 1 ? "mission" : "missions"}
                  </span>
                </div>
              ))
            ) : (
              <p>No specialist steps recorded.</p>
            )}
            <h3>Events on this date</h3>
            <p>
              {d.shown} shown · {d.saved} saved · {d.dismissed} dismissed ·{" "}
              {d.ignored} ignored
            </p>
            <small>
              Displays may belong to earlier missions. A published pick counts
              as shown only after it reaches Discover.
            </small>
          </details>
          <small className="day-zone">Report time zone · {d.timezone}</small>
        </>
      )}
    </section>
  );
}
const size = 8;
function History({ select }: { select: Select }) {
  const [mode, source] = useState("");
  const [state, filter] = useState("");
  const [offset, move] = useState(0);
  const params = new URLSearchParams({
    limit: String(size + 1),
    offset: String(offset),
  });
  if (mode) params.set("scheduled", mode);
  if (state) params.set("status", state);
  const query = useQuery({
    queryKey: ["runs", params.toString()],
    queryFn: () => api("missions?" + params, runs),
    staleTime: 0,
    refetchInterval: (q) =>
      q.state.data?.some((r) => r.status === "running") ? 4000 : 60000,
    refetchOnWindowFocus: true,
  });
  return (
    <section className="run-list" aria-label="Mission history">
      <div className="activity-line">
        <h2>Mission history</h2>
        <div className="history-filters">
          <select
            aria-label="Mission source"
            value={mode}
            onChange={(e) => {
              source(e.target.value);
              move(0);
            }}
          >
            <option value="">All sources</option>
            <option value="false">Manual</option>
            <option value="true">Automatic</option>
          </select>
          <select
            aria-label="Mission status"
            value={state}
            onChange={(e) => {
              filter(e.target.value);
              move(0);
            }}
          >
            <option value="">All statuses</option>
            {status.options.map((s) => (
              <option key={s} value={s}>
                {human(s)}
              </option>
            ))}
          </select>
        </div>
      </div>
      <small>Most recent first · Times on this device</small>
      <Pending query={query} />
      {query.data?.length === 0 && (
        <p>
          {mode || state || offset
            ? "No matching missions."
            : "No missions yet. Choose Run now to try your first search."}
        </p>
      )}
      {query.data?.slice(0, size).map((r) => (
        <button className="run-row" key={r.id} onClick={() => select(r.id)}>
          <span className="run-icon">
            {r.scheduled_for ? <CalendarClock /> : <Clapperboard />}
          </span>
          <span>
            <strong>{r.scheduled_for ? "Automatic" : "Manual"}</strong>
            <small>
              {new Date(r.created_at).toLocaleString(undefined, {
                dateStyle: "medium",
                timeStyle: "short",
              })}
            </small>
          </span>
          <span className="run-stats">
            {r.result_count} {r.result_count === 1 ? "pick" : "picks"} ·{" "}
            {r.catalogue_calls} calls
            <small>
              {r.selected_agents.length
                ? "Selected · " + r.selected_agents.map(agentName).join(", ")
                : "No specialist selected"}
            </small>
          </span>
          <span className="run-status" data-status={r.status}>
            {human(r.status)}
          </span>
          <ChevronRight size={17} />
        </button>
      ))}
      {(offset > 0 || (query.data?.length ?? 0) > size) && (
        <div className="activity-line run-paging">
          <button
            disabled={!offset || query.isFetching}
            onClick={() => move(offset - size)}
          >
            <ChevronLeft size={16} />
            Newer
          </button>
          <small>Page {1 + offset / size}</small>
          <button
            disabled={(query.data?.length ?? 0) <= size || query.isFetching}
            onClick={() => move(offset + size)}
          >
            Older
            <ChevronRight size={16} />
          </button>
        </div>
      )}
    </section>
  );
}
export function Run({
  id,
  films,
}: {
  id: string;
  films: (items: Card[]) => ReactNode;
}) {
  const client = useQueryClient();
  const [confirm, ask] = useState(false);
  const key = ["run", id];
  const query = useQuery({
    queryKey: key,
    queryFn: () => api("missions/" + id, report),
    staleTime: 0,
    refetchInterval: (q) => (q.state.data?.status === "running" ? 3000 : false),
  });
  const cancel = useMutation({
    mutationFn: () => api("missions/" + id + "/cancel", report, "POST"),
    onSuccess: async (result) => {
      await client.cancelQueries({ queryKey: key });
      client.setQueryData(key, result);
      ask(false);
      refreshActivity(client);
    },
  });
  const r = query.data;
  return (
    <div className="mission-report">
      <h2>Mission details</h2>
      <Pending query={query} />
      {r && (
        <>
          <div className="activity-line">
            <strong>
              {r.scheduled_for ? "Automatic" : "Manual"} ·{" "}
              {new Date(r.created_at).toLocaleString()}
            </strong>
            <span className="run-status" data-status={r.status}>
              {human(r.status)}
            </span>
          </div>
          {r.scheduled_for && (
            <small>
              Scheduled for {new Date(r.scheduled_for).toLocaleString()}
            </small>
          )}
          <p>
            {r.attempts} attempts · {r.catalogue_calls} catalogue calls ·{" "}
            {r.results.length} picks
          </p>
          {r.reason && <p>{human(r.reason)}</p>}
          {!!r.shortfall && <p>{r.shortfall} fewer than requested.</p>}
          {canCancel(r.status) && (
            <div className="run-cancel">
              {confirm ? (
                <>
                  <p>
                    Stop this mission? A catalogue request already in progress
                    may finish. Your schedule stays unchanged.
                  </p>
                  <button
                    className="secondary"
                    disabled={cancel.isPending}
                    onClick={() => cancel.mutate()}
                  >
                    Confirm cancellation
                  </button>
                  <button
                    disabled={cancel.isPending}
                    onClick={() => ask(false)}
                  >
                    Keep mission
                  </button>
                </>
              ) : (
                <button className="secondary" onClick={() => ask(true)}>
                  Cancel mission
                </button>
              )}
              {cancel.error && <p role="alert">{cancel.error.message}</p>}
            </div>
          )}
          {r.results.length > 0 && (
            <>
              <h3>Published picks</h3>
              {films(r.results)}
            </>
          )}
          <h3>Specialists</h3>
          <p>
            Selected ·{" "}
            {r.selected_agents.map(agentName).join(", ") || "None recorded"}
          </p>
          <p>
            Recorded steps ·{" "}
            {participation(r).map(agentName).join(", ") || "None recorded"}
          </p>
          {r.routing && (
            <>
              <p>
                Routing · {human(r.routing.mode)} · {human(r.routing.reason)}
              </p>
              {r.routing.attempts.map((t, i) => (
                <small key={i}>
                  {human(t.provider)} · {human(t.outcome)} · {t.elapsed_ms} ms
                </small>
              ))}
            </>
          )}
          {r.failures.map((f, i) => (
            <p key={i}>
              Attempt {f.attempt} · {human(f.node)} · {human(f.reason)}
            </p>
          ))}
          {Object.keys(r.rejected).length > 0 && (
            <p>Excluded · {countReasons(r.rejected)}</p>
          )}
          <details>
            <summary>Execution trace</summary>
            <small>
              Graph {r.graph_version}
              {r.profile_version != null
                ? " · Profile v" + r.profile_version
                : ""}
            </small>
            {r.trace.length === 0 && <p>No steps recorded yet.</p>}
            {r.trace.map((t, i) => (
              <div key={i} className="trace-step">
                <span>
                  {agentName(t.node)} · {human(t.action)}
                  {t.tmdb_id != null ? " · #" + t.tmdb_id : ""}
                </span>
                <small>
                  <Timer size={13} />
                  {t.elapsed_ms} ms
                </small>
              </div>
            ))}
          </details>
          <small>Mission {r.id}</small>
        </>
      )}
    </div>
  );
}
