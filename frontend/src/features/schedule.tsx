"use client";
import { useRef, useState, type FormEvent } from "react";
import {
  useQuery,
  useMutation,
  useQueryClient,
  type QueryClient,
} from "@tanstack/react-query";
import {
  CalendarClock,
  Play,
  Pause,
  Settings2,
  Check,
  ArrowUpRight,
} from "lucide-react";
import { api, ScheduleConflict } from "@/lib/api";
import { agentName, agentNames, focuses, filters } from "@/lib/discovery";
import { human, toggle } from "@/lib/films";
import {
  agentsOf,
  editable,
  inZone,
  schedule,
  update,
  weekdays,
  report,
  type Schedule,
  type ScheduleUpdate,
} from "@/lib/activity";

type Select = (id: string) => void;
export function refreshActivity(client: QueryClient) {
  for (const key of ["runs", "daily", "schedule", "run", "discover"])
    void client.invalidateQueries({ queryKey: [key] });
}
function useSave() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (change: ScheduleUpdate) =>
      api("autonomy", schedule, "PUT", change),
    onSuccess: async (data) => {
      await client.cancelQueries({ queryKey: ["schedule"] });
      client.setQueryData<Schedule>(["schedule"], (old) =>
        old && old.revision > data.revision ? old : data,
      );
      refreshActivity(client);
    },
  });
}

export function SchedulePanel({
  select,
  edit,
}: {
  select: Select;
  edit: (value: ScheduleUpdate) => void;
}) {
  const query = useQuery({
    queryKey: ["schedule"],
    queryFn: () => api("autonomy", schedule),
    staleTime: 0,
    refetchInterval: 60000,
    refetchOnWindowFocus: true,
  });
  const data = query.data;
  if (!data)
    return (
      <section className="calendar-panel">
        {query.error ? (
          <p role="alert">
            Schedule unavailable.{" "}
            <button className="link" onClick={() => query.refetch()}>
              Retry schedule
            </button>
          </p>
        ) : (
          <p role="status">Loading schedule…</p>
        )}
      </section>
    );
  const s = data.settings;
  const draft = editable(data);
  const state = !s.enabled ? "Off" : s.paused ? "Paused" : "Enabled";
  return (
    <section className="calendar-panel" aria-label="Automatic discovery">
      <div className="activity-line">
        <h2>Automatic discovery</h2>
        <span className="schedule-state" data-on={state === "Enabled"}>
          {state}
        </span>
      </div>
      <div className="clock-face">
        <CalendarClock aria-hidden size={30} />
        <time dateTime={s.local_time}>{s.local_time}</time>
        <small>
          {s.frequency === "weekly" && s.weekday !== null
            ? weekdays[s.weekday] + "s"
            : "Daily"}
          <br />
          {s.timezone}
        </small>
      </div>
      {data.next_run_at && (
        <p>
          {s.paused ? "Paused at slot" : "Next slot"} ·{" "}
          {inZone(data.next_run_at, s.timezone)}
        </p>
      )}
      {data.last_mission_id && (
        <button
          className="last-slot"
          onClick={() => select(data.last_mission_id!)}
        >
          Last automatic run · {human(data.last_status ?? "unknown")}{" "}
          <ArrowUpRight size={16} />
        </button>
      )}
      {query.error && (
        <p role="alert">
          Refresh failed. Check your connection before making changes.
        </p>
      )}
      {draft ? (
        <ScheduleActions
          key={data.revision}
          draft={draft}
          edit={edit}
          select={select}
          disabled={!!query.error}
        />
      ) : (
        <p>
          This template uses advanced API settings. Manage it through the
          backend to preserve its routing and observations.
        </p>
      )}
      <details>
        <summary>How automatic runs work</summary>
        <p>
          Keep your computer on. From the backend folder, run{" "}
          <code>uv run --locked python -m app.scheduling --watch</code> or use
          Windows Task Scheduler. Missed slots become one catch-up. This page
          cannot check if the worker is running.
        </p>
      </details>
    </section>
  );
}

function ScheduleActions({
  draft,
  edit,
  select,
  disabled,
}: {
  draft: ScheduleUpdate;
  edit: (value: ScheduleUpdate) => void;
  select: Select;
  disabled: boolean;
}) {
  const client = useQueryClient();
  const save = useSave();
  const [disabling, confirm] = useState(false);
  const { settings: s } = draft;
  const m = s.mission;
  const retryId = useRef<string | null>(null);
  const run = useMutation({
    mutationFn: (id: string) =>
      api("missions", report, "POST", filters.parse({ ...m, id })),
    onSuccess: (r) => {
      retryId.current = null;
      client.setQueryData(["run", r.id], r);
    },
    onSettled: () => refreshActivity(client),
  });
  const busy =
    disabled || save.isPending || save.error instanceof ScheduleConflict;
  function launch() {
    if (run.isPending) return;
    retryId.current ??= crypto.randomUUID();
    run.mutate(retryId.current);
  }
  return (
    <>
      <p className="schedule-spec">
        {agentsOf(m).map(agentName).join(" · ") || "Filters only"}
        {m.intent === "investigation" ? " · Investigation" : ""}
        {m.intent === "thriller" && agentsOf(m).length > 1
          ? " (thriller required)"
          : ""}
        <br />
        Up to {m.limit ?? 5} {(m.limit ?? 5) === 1 ? "pick" : "picks"}
        {m.max_runtime ? " · ≤ " + m.max_runtime + " min" : ""}
        {m.signals_region ? " · Feeds for " + m.signals_region : ""}
      </p>
      <div className="schedule-controls">
        <button
          className="primary"
          disabled={busy || run.isPending || disabling}
          onClick={launch}
        >
          <Play size={16} fill="currentColor" />
          {run.isPending ? "Running…" : run.error ? "Retry run" : "Run now"}
        </button>
        <button
          className="secondary"
          disabled={busy || run.isPending || disabling}
          onClick={() => edit(draft)}
        >
          <Settings2 size={16} />
          {s.enabled ? "Edit schedule" : "Set schedule"}
        </button>
      </div>
      <small>
        Run now uses these settings once. It leaves the schedule unchanged.
      </small>
      {run.variables && (
        <button
          className="link last-slot"
          onClick={() => select(run.variables)}
        >
          View manual run{run.data ? " · " + human(run.data.status) : ""}{" "}
          <ArrowUpRight size={15} />
        </button>
      )}
      {run.error && (
        <p role="alert">
          {run.error.message} Check history before starting another run.
        </p>
      )}
      {s.enabled && (
        <div className="schedule-controls secondary-controls">
          {disabling ? (
            <>
              <p>
                Turning off automatic discovery cancels unfinished automatic
                runs.
              </p>
              <button
                disabled={busy}
                onClick={() =>
                  save.mutate({
                    revision: draft.revision,
                    settings: { ...s, enabled: false, paused: false },
                  })
                }
              >
                Confirm turn off
              </button>
              <button disabled={save.isPending} onClick={() => confirm(false)}>
                Keep schedule
              </button>
            </>
          ) : (
            <>
              <button
                disabled={busy}
                onClick={() =>
                  save.mutate({
                    revision: draft.revision,
                    settings: { ...s, paused: !s.paused },
                  })
                }
              >
                {s.paused ? <Play size={15} /> : <Pause size={15} />}
                {s.paused ? "Resume schedule" : "Pause schedule"}
              </button>
              <button disabled={busy} onClick={() => confirm(true)}>
                Turn off
              </button>
            </>
          )}
        </div>
      )}
      {save.error && (
        <p role="alert">
          {save.error.message}{" "}
          <button className="link" onClick={() => refreshActivity(client)}>
            Reload schedule
          </button>
        </p>
      )}
      <p className="worker-note">
        Automatic runs require a local worker. Worker status is unknown.
      </p>
    </>
  );
}

export function ScheduleEditor({
  initial,
  close,
}: {
  initial: ScheduleUpdate;
  close: () => void;
}) {
  const save = useSave();
  const client = useQueryClient();
  const { settings: s } = initial;
  const m = s.mission;
  const [weekly, setWeekly] = useState(s.frequency === "weekly");
  const [agents, choose] = useState<string[]>(agentsOf(m));
  const [error, warn] = useState("");
  const stale = save.error instanceof ScheduleConflict;
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (stale || save.isPending) return;
    const data = new FormData(event.currentTarget);
    const value = (key: string) => String(data.get(key) ?? "").trim();
    const num = (key: string) => (value(key) ? Number(value(key)) : undefined);
    const timezone = value("timezone");
    const intent = agents.length
      ? value("strategy") || "specialists"
      : "filters";
    const implicitThriller =
      !m.agents &&
      agents.length === 1 &&
      agents[0] === "thriller" &&
      intent !== "specialists";
    const settings = {
      enabled: !!value("enabled"),
      paused: !!value("enabled") && s.paused,
      local_time: value("time"),
      timezone,
      frequency: weekly ? "weekly" : "daily",
      weekday: weekly ? num("weekday") : null,
      mission: {
        intent,
        agents: agents.length && !implicitThriller ? agents : undefined,
        limit: num("limit"),
        max_runtime: num("runtime"),
        sci_fi_focus: value("focus") || undefined,
        diversify_languages: !!value("diverse"),
        signals_region: value("region").toUpperCase() || undefined,
        year_from: num("from"),
        year_to: num("to"),
        origin_country: value("country").toUpperCase() || undefined,
        original_language: value("language").toLowerCase() || undefined,
        exclude: value("exclude")
          ? value("exclude")
              .split(/[,\s]+/)
              .map(Number)
          : [],
      },
    };
    const parsed = update.safeParse({ revision: initial.revision, settings });
    if (!parsed.success) {
      warn(
        "Check the time, timezone, year range, two-letter codes and excluded film IDs.",
      );
      return;
    }
    warn("");
    save.mutate(parsed.data, { onSuccess: close });
  }
  return (
    <form className="tuning calendar-edit" onSubmit={submit}>
      <h2>Discovery schedule</h2>
      <p>
        Choose a local time and a film search to repeat. You can also save the
        search with automation off.
      </p>
      <fieldset disabled={save.isPending || stale}>
        <label className="row">
          <input type="checkbox" name="enabled" defaultChecked={s.enabled} />
          Enable automatic discovery
        </label>
        {s.paused && (
          <small>The schedule stays paused until you resume it.</small>
        )}
        <div className="fields">
          <label>
            Frequency
            <select
              value={weekly ? "weekly" : "daily"}
              onChange={(e) => setWeekly(e.target.value === "weekly")}
            >
              <option value="daily">Daily</option>
              <option value="weekly">Weekly</option>
            </select>
          </label>
          <label>
            Local time
            <input
              required
              name="time"
              type="time"
              defaultValue={s.local_time}
            />
          </label>
          {weekly && (
            <label>
              Weekday
              <select name="weekday" defaultValue={s.weekday ?? 0}>
                {weekdays.map((d, i) => (
                  <option value={i} key={d}>
                    {d}
                  </option>
                ))}
              </select>
            </label>
          )}
          <label>
            Time zone
            <input
              name="timezone"
              required
              list="zones"
              defaultValue={s.timezone}
              maxLength={80}
            />
          </label>
          <datalist id="zones">
            {[
              ...new Set([
                "UTC",
                "Asia/Kolkata",
                ...(Intl.supportedValuesOf?.("timeZone") ?? []),
              ]),
            ].map((zone) => (
              <option key={zone} value={zone} />
            ))}
          </datalist>
        </div>
        <h3>Specialists</h3>
        <div className="options">
          {Object.entries(agentNames).map(([id, label]) => (
            <button
              type="button"
              key={id}
              aria-pressed={agents.includes(id)}
              onClick={() => choose(toggle(agents, id))}
            >
              {agents.includes(id) && <Check size={14} />}
              {label}
            </button>
          ))}
        </div>
        {!agents.length && (
          <small>Filters only. No specialist will be requested.</small>
        )}
        {agents.includes("thriller") && (
          <label>
            Thriller requirement
            <select
              name="strategy"
              defaultValue={
                m.intent === "investigation" || m.intent === "thriller"
                  ? m.intent
                  : "specialists"
              }
            >
              <option value="specialists">Any selected specialist</option>
              <option value="thriller">Require thriller evidence</option>
              <option value="investigation">Require an investigation</option>
            </select>
          </label>
        )}
        {agents.includes("sci_fi") && (
          <label>
            Sci-Fi focus
            <select name="focus" defaultValue={m.sci_fi_focus ?? ""}>
              <option value="">Any</option>
              {focuses.map((f) => (
                <option key={f} value={f}>
                  {human(f)}
                </option>
              ))}
            </select>
          </label>
        )}
        <div className="fields">
          <label>
            Number of picks
            <select name="limit" defaultValue={m.limit ?? 5}>
              {[1, 2, 3, 4, 5].map((n) => (
                <option key={n}>{n}</option>
              ))}
            </select>
          </label>
          <label>
            Maximum runtime
            <input
              type="number"
              min="1"
              max="1000"
              name="runtime"
              placeholder="Minutes"
              defaultValue={m.max_runtime}
            />
          </label>
        </div>
        <details
          open={
            !!(
              m.year_from ||
              m.year_to ||
              m.original_language ||
              m.origin_country ||
              m.signals_region ||
              m.exclude?.length ||
              m.diversify_languages
            )
          }
        >
          <summary>Years, regions and exclusions</summary>
          <div className="fields">
            <label>
              From year
              <input
                type="number"
                min="1880"
                max="2200"
                name="from"
                defaultValue={m.year_from}
              />
            </label>
            <label>
              Through year
              <input
                type="number"
                min="1880"
                max="2200"
                name="to"
                defaultValue={m.year_to}
              />
            </label>
            <label>
              Language
              <input
                name="language"
                maxLength={2}
                placeholder="ko"
                defaultValue={m.original_language}
              />
            </label>
            <label>
              Origin country
              <input
                name="country"
                maxLength={2}
                placeholder="KR"
                defaultValue={m.origin_country}
              />
            </label>
          </div>
          <label>
            Trending and now playing region
            <input
              name="region"
              maxLength={2}
              placeholder="IN"
              defaultValue={m.signals_region}
            />
          </label>
          <label>
            Exclude TMDB IDs
            <input name="exclude" defaultValue={m.exclude?.join(", ")} />
          </label>
          <label className="row">
            <input
              type="checkbox"
              name="diverse"
              defaultChecked={m.diversify_languages}
            />
            Vary languages
          </label>
        </details>
        <p>
          Changing the calendar or search retires unfinished automatic runs. A
          local scheduler must be running.
        </p>
        <button className="primary" type="submit">
          {save.isPending ? "Saving…" : "Save schedule"}
        </button>
      </fieldset>
      {(error || save.error) && (
        <p role="alert">
          {error ||
            (save.error?.message.startsWith("Check your choices")
              ? "Check the IANA time zone and search settings."
              : save.error?.message)}
        </p>
      )}
      {stale && (
        <button
          type="button"
          className="link"
          onClick={() => {
            refreshActivity(client);
            close();
          }}
        >
          Reload schedule
        </button>
      )}
    </form>
  );
}
