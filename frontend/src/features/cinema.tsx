"use client";
import { useState, useEffect, useRef } from "react";
import {
  QueryClient,
  QueryClientProvider,
  useQuery,
} from "@tanstack/react-query";
import {
  Search,
  Bookmark,
  ChevronLeft,
  ChevronRight,
  X,
  SlidersHorizontal,
  Compass,
  LibraryBig,
  Fingerprint,
  Activity,
  Check,
  Plus,
  Clapperboard,
} from "lucide-react";
import {
  type Film,
  shelf,
  filmSchema,
  imageUrl,
  human,
  localSearch,
  duration,
} from "@/lib/films";
import { api, search, profile, runs, mission } from "@/lib/api";
import { Meta, Spotlight } from "./spotlight";
import { Library, type LibraryTab } from "./library";
import type { Entry } from "@/lib/library";
import { CheckIn } from "./forms";
import { RunDiscovery } from "./tune";
import {
  useDiscovery,
  ShelfPicker,
  Summary,
  Recommendation,
  Evidence,
} from "./discovery";
import type { Card } from "@/lib/discovery";
import Image from "next/image";

const sections = [
  ["Discover", Compass],
  ["Library", LibraryBig],
  ["Taste profile", Fingerprint],
  ["Activity", Activity],
] as const;
type Section = (typeof sections)[number][0];
type Panel =
  | { type: "search" | "tune" }
  | { type: "details"; film: Film }
  | { type: "check"; film?: Film; id?: string; edit?: Entry; rewatch?: Entry }
  | { type: "run"; id: string };
const bookmark = filmSchema.omit({
  explanation: true,
  fit_label: true,
  coverage: true,
  caution: true,
  evidence: true,
});
const storage = "cinexis.watchlist.v1";
type Open = (film: Film) => void;

export default function Cinema() {
  const [client] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            retry: false,
            refetchOnWindowFocus: false,
            staleTime: 15000,
          },
          mutations: { retry: false },
        },
      }),
  );
  return (
    <QueryClientProvider client={client}>
      <App />
    </QueryClientProvider>
  );
}

function App() {
  const [section, setSection] = useState<Section>("Discover");
  const [stack, panels] = useState<Panel[]>([]);
  const panel = stack.at(-1);
  const [tab, select] = useState<LibraryTab>("Watchlist");
  const [saved, update] = useState<Film[]>([]);
  const [notice, warn] = useState("");
  const home = useDiscovery(section === "Discover");
  const { result } = home;
  const rail = useRef<HTMLDivElement>(null);
  function show(p: Panel) {
    panels((s) => [...s, p]);
  }
  const open: Open = (film) => show({ type: "details", film });
  function navigate(next: Section) {
    setSection(next);
    panels([]);
    window.scrollTo(0, 0);
  }
  useEffect(() => {
    function restore() {
      try {
        update(
          bookmark
            .array()
            .parse(JSON.parse(localStorage.getItem(storage) ?? "[]")),
        );
      } catch {
        warn("Could not load this browser’s watchlist.");
      }
    }
    restore();
    const shortcut = (e: KeyboardEvent) => {
      if (
        !document.querySelector("dialog[open]") &&
        (e.metaKey || e.ctrlKey) &&
        e.key === "k"
      ) {
        e.preventDefault();
        panels([{ type: "search" }]);
      }
    };
    window.addEventListener("storage", restore);
    window.addEventListener("keydown", shortcut);
    return () => {
      window.removeEventListener("storage", restore);
      window.removeEventListener("keydown", shortcut);
    };
  }, []);
  function save(f: Film) {
    const has = saved.some((x) => x.tmdb_id === f.tmdb_id);
    const next = has
      ? saved.filter((x) => x.tmdb_id !== f.tmdb_id)
      : [bookmark.parse(f), ...saved];
    try {
      localStorage.setItem(storage, JSON.stringify(next));
      update(next);
      warn("");
    } catch {
      warn("Could not save. Allow browser storage and try again.");
    }
  }
  function slide(dir: number) {
    const row = rail.current;
    if (!row) return;
    const end = row.scrollWidth - row.clientWidth;
    const left =
      dir === 1 && row.scrollLeft >= end - 2
        ? 0
        : dir === -1 && row.scrollLeft < 2
          ? end
          : row.scrollLeft + dir * row.clientWidth * 0.86;
    row.scrollTo({
      left,
      behavior: matchMedia("(prefers-reduced-motion: reduce)").matches
        ? "instant"
        : "smooth",
    });
  }
  const close = () => panels([]);
  return (
    <>
      <header>
        <button
          className="brand"
          onClick={() => navigate("Discover")}
          aria-label="CINEXIS home"
        >
          <svg
            width="38"
            height="38"
            viewBox="0 0 40 40"
            fill="currentColor"
            aria-hidden
          >
            <path d="M36 8A19 19 0 1 0 36 32L29 25A10 10 0 1 1 29 15Z" />
            <path d="M18 11.5 32 20 18 28.5Z" />
          </svg>
          CINEXIS
        </button>
        <nav>
          {sections.map(([s, Icon]) => (
            <button
              key={s}
              aria-current={section === s ? "page" : undefined}
              onClick={() => navigate(s)}
            >
              <Icon />
              {s}
            </button>
          ))}
        </nav>
        <div className="tools">
          <button
            aria-label="Search films"
            onClick={() => show({ type: "search" })}
          >
            <Search />
          </button>
          <button
            aria-label="Open watchlist"
            onClick={() => {
              select("Watchlist");
              navigate("Library");
            }}
          >
            <Bookmark />
            {!!saved.length && <i />}
          </button>
          <button
            className="avatar"
            aria-label="My taste profile"
            onClick={() => navigate("Taste profile")}
          />
        </div>
      </header>
      <main>
        {section === "Discover" ? (
          <>
            <Spotlight open={open} saved={saved} save={save} />
            <section className="collection">
              <div className="section-title">
                <h2>{result ? "Mission picks" : "Curated picks"}</h2>
                <button className="tune" onClick={() => show({ type: "tune" })}>
                  <SlidersHorizontal />
                  Tune picks
                </button>
                {!result && (
                  <>
                    <button
                      className="mini"
                      aria-label="Previous picks"
                      onClick={() => slide(-1)}
                    >
                      <ChevronLeft />
                    </button>
                    <button
                      className="mini"
                      aria-label="Next picks"
                      onClick={() => slide(1)}
                    >
                      <ChevronRight />
                    </button>
                  </>
                )}
              </div>
              <ShelfPicker state={home} />
              {result && <Summary s={result} />}
              <div
                className={result ? "posters mission-list" : "posters rail"}
                ref={rail}
              >
                {result
                  ? result.results.map((f) => (
                      <Recommendation
                        key={f.mission_id + ":" + f.tmdb_id}
                        root={result.id}
                        card={f}
                        covered={!!panel}
                      >
                        <Poster
                          film={f}
                          open={open}
                          save={save}
                          saved={saved.some((x) => x.tmdb_id === f.tmdb_id)}
                        />
                      </Recommendation>
                    ))
                  : shelf.map((f) => (
                      <Poster
                        key={f.tmdb_id}
                        film={f}
                        open={open}
                        save={save}
                        saved={saved.some((x) => x.tmdb_id === f.tmdb_id)}
                      />
                    ))}
              </div>
            </section>
          </>
        ) : (
          <section className="page">
            {section !== "Library" && <h1>{section}</h1>}
            {section === "Library" ? (
              <Library
                tab={tab}
                select={select}
                bookmarks={saved}
                search={() => show({ type: "search" })}
                manual={() => show({ type: "check" })}
                edit={(edit) => show({ type: "check", edit })}
                rewatch={(rewatch) => show({ type: "check", rewatch })}
                resume={(id) => show({ type: "check", id })}
                poster={(film) => (
                  <Poster
                    film={film}
                    open={open}
                    saved={saved.some((f) => f.tmdb_id === film.tmdb_id)}
                    save={save}
                  />
                )}
              />
            ) : section === "Taste profile" ? (
              <Taste />
            ) : (
              <Runs select={(id) => show({ type: "run", id })} />
            )}
          </section>
        )}
      </main>
      <footer>
        This product uses the TMDB API but is not endorsed or certified by TMDB.
      </footer>
      {panel && (
        <Modal
          key={panel.type}
          close={close}
          back={
            stack.length > 1 ? () => panels((s) => s.slice(0, -1)) : undefined
          }
          title={panel.type}
        >
          {panel.type === "search" && <Find open={open} />}
          {panel.type === "details" && (
            <Details
              film={panel.film}
              saved={saved.some((f) => f.tmdb_id === panel.film.tmdb_id)}
              save={save}
              check={() => panels([{ type: "check", film: panel.film }])}
            />
          )}
          {panel.type === "check" && (
            <CheckIn
              edit={panel.edit}
              rewatch={panel.rewatch}
              id={panel.id}
              film={panel.film}
              close={close}
            />
          )}
          {panel.type === "tune" && (
            <RunDiscovery
              current={result?.results.map((f) => f.tmdb_id) ?? []}
              done={(run) => {
                home.publish(run);
                close();
                requestAnimationFrame(() => {
                  if (rail.current) rail.current.scrollLeft = 0;
                  document
                    .querySelector(".collection")
                    ?.scrollIntoView({ block: "nearest" });
                });
              }}
            />
          )}
          {panel.type === "run" && <Run id={panel.id} open={open} />}
          {notice && <p role="alert">{notice}</p>}
        </Modal>
      )}
      {notice && !panel && (
        <button className="toast" role="alert" onClick={() => warn("")}>
          {notice}
          <X />
        </button>
      )}
    </>
  );
}
function Art({ film }: { film: Film }) {
  const [failed, fail] = useState(false);
  const url = imageUrl(film.poster_url);
  return (
    <div className="art">
      {url && !failed ? (
        <Image
          src={url}
          fill
          loading={url.startsWith("/film/") ? "eager" : "lazy"}
          unoptimized
          alt=""
          onError={() => fail(true)}
        />
      ) : (
        <Clapperboard />
      )}
    </div>
  );
}
function Poster({
  film,
  open,
  save,
  saved,
}: {
  film: Film;
  open: Open;
  save: Open;
  saved: boolean;
}) {
  return (
    <article>
      <button
        className="poster"
        aria-label={film.title}
        onClick={() => open(film)}
      >
        <Art film={film} />
        <strong>{film.title}</strong>
        <small>
          {[
            film.release_year,
            "contributions" in film && film.runtime_minutes
              ? duration(film.runtime_minutes)
              : null,
            film.genres?.[0] ?? film.original_language?.toUpperCase(),
          ]
            .filter(Boolean)
            .join(" · ")}
        </small>
      </button>
      <button
        className="mark"
        aria-pressed={saved}
        aria-label={"Watchlist " + film.title}
        onClick={() => save(film)}
      >
        <Bookmark fill={saved ? "currentColor" : "none"} />
      </button>
    </article>
  );
}
function Modal({
  title,
  children,
  close,
  back,
}: {
  title: string;
  children: React.ReactNode;
  close: () => void;
  back?: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = ref.current!;
    el.showModal();
    return () => el.close();
  }, []);
  return (
    <dialog
      ref={ref}
      aria-label={title}
      onCancel={close}
      onClick={(e) => {
        if (e.target === ref.current) close();
      }}
    >
      <div className="dialog-content">
        <div className="modal-tools">
          {back && (
            <button onClick={back}>
              <ChevronLeft />
              Back
            </button>
          )}
          <button className="mini ml-auto" onClick={close} aria-label="Close">
            <X />
          </button>
        </div>
        {children}
      </div>
    </dialog>
  );
}
function FilmRows({ items, open }: { items: Film[]; open: Open }) {
  return items.map((f) => (
    <button className="list" key={f.tmdb_id} onClick={() => open(f)}>
      <Art film={f} />
      <span>
        {f.title}
        <small>
          {[
            f.original_title !== f.title ? f.original_title : null,
            f.release_year,
            f.original_language?.toUpperCase(),
          ]
            .filter(Boolean)
            .join(" \u00b7 ")}
        </small>
      </span>
      <ChevronRight className="ml-auto" />
    </button>
  ));
}
function Find({ open }: { open: Open }) {
  const [text, set] = useState("");
  const [q, submit] = useState("");
  const [year, setYear] = useState("");
  const remote = useQuery({
    queryKey: ["search", q, year],
    queryFn: () =>
      api(
        "movies/search?query=" +
          encodeURIComponent(q) +
          (year ? "&year=" + year : ""),
        search,
      ),
    enabled: !!q,
  });
  const items = localSearch(text).filter(
    (f) => !year || String(f.release_year) === year,
  );
  const films =
    q && remote.data
      ? [
          ...items,
          ...remote.data.results.filter(
            (r) => !items.some((i) => i.tmdb_id === r.tmdb_id),
          ),
        ]
      : items;
  return (
    <>
      <h2>Find a film</h2>
      <form
        className="row find-film"
        onSubmit={(e) => {
          e.preventDefault();
          if (q === text.trim() && q) remote.refetch();
          else submit(text.trim());
        }}
      >
        <input
          type="search"
          autoFocus
          maxLength={200}
          placeholder="Search by title"
          aria-label="Movie title"
          value={text}
          onChange={(e) => {
            set(e.target.value);
            submit("");
          }}
        />
        <input
          type="number"
          placeholder="Year"
          aria-label="Release year"
          min="1880"
          max="2100"
          value={year}
          onChange={(e) => {
            setYear(e.target.value);
            submit("");
          }}
        />
        <button
          className="primary"
          disabled={!text.trim() || remote.isFetching}
        >
          Search
        </button>
      </form>
      <p className="my-4">
        {remote.isFetching
          ? "Searching TMDB…"
          : remote.error
            ? "TMDB unavailable. Showing local matches."
            : q
              ? "Local collection and TMDB"
              : "Local collection · Search to include TMDB"}
      </p>
      {!films.length && !remote.isFetching && (
        <p>No matches. Try another title.</p>
      )}
      <FilmRows items={films} open={open} />
    </>
  );
}
function Details({
  film,
  save,
  saved,
  check,
}: {
  film: Film;
  save: Open;
  saved: boolean;
  check: () => void;
}) {
  const info = useQuery({
    queryKey: ["film", film.tmdb_id],
    queryFn: () => api("movies/" + film.tmdb_id, filmSchema),
    enabled: !film.overview,
  });
  const f = info.data ?? film;
  return (
    <>
      <div className="detail">
        <Art film={f} />
        <div>
          <h2>{f.title}</h2>
          {f.original_title && f.original_title !== f.title && (
            <small>{f.original_title}</small>
          )}
          <Meta film={f} />
          <small>TMDB #{f.tmdb_id}</small>
          <p>
            {f.overview ??
              (info.isFetching ? "Loading details…" : "Synopsis unavailable.")}
          </p>
          {f.directors?.length ? (
            <small>Directed by {f.directors.join(", ")}</small>
          ) : null}
          {f.cast?.length ? (
            <small>{f.cast.slice(0, 4).join(", ")}</small>
          ) : null}
        </div>
      </div>
      {"contributions" in film && <Evidence card={film as Card} />}
      <div className="actions">
        <button className="primary" onClick={check}>
          Log viewing
        </button>
        <button className="secondary" onClick={() => save(film)}>
          {saved ? <Check /> : <Plus />}
          {saved ? "In watchlist" : "Watchlist"}
        </button>
      </div>
    </>
  );
}

export function Pending({
  query,
}: {
  query: { isPending: boolean; error: Error | null; refetch: () => unknown };
}) {
  return query.error ? (
    <div role="alert">
      <p>{query.error.message}</p>
      <button className="link" onClick={() => query.refetch()}>
        Retry
      </button>
    </div>
  ) : query.isPending ? (
    <p role="status">Loading…</p>
  ) : null;
}
function Taste() {
  const query = useQuery({
    queryKey: ["profile"],
    queryFn: () => api("profile", profile),
  });
  return (
    <>
      <p>Preferences inferred from your check-ins and explicit corrections.</p>
      <Pending query={query} />
      {Object.entries(query.data?.preferences ?? {}).map(([name, p]) => (
        <details key={name}>
          <summary>
            {human(name)}
            <small>
              {human(p.preferred ?? "unknown")} · {human(p.status)} ·{" "}
              {p.evidence_count} observations
            </small>
          </summary>
          {!p.evidence.length && <p>No supporting answers yet.</p>}
          {p.evidence.map((e, i) => (
            <p key={i}>
              {human(e.question_id)} — {human(e.reason)}
            </p>
          ))}
        </details>
      ))}
    </>
  );
}
function Runs({ select }: { select: (id: string) => void }) {
  const query = useQuery({
    queryKey: ["runs"],
    queryFn: () => api("missions", runs),
  });
  return (
    <>
      <p>Recent manual and scheduled discovery missions.</p>
      <Pending query={query} />
      {query.data?.length === 0 && (
        <p>Choose Tune picks in Discover to run your first mission.</p>
      )}
      {query.data?.map((r) => (
        <button className="list" key={r.id} onClick={() => select(r.id)}>
          <span>
            {r.scheduled_for ? "Scheduled" : "Manual"} ·{" "}
            {new Date(r.created_at).toLocaleString()}
            <small>
              {human(r.status)} · {r.result_count} films · {r.catalogue_calls}{" "}
              catalogue calls
            </small>
          </span>
          <ChevronRight className="ml-auto" />
        </button>
      ))}
    </>
  );
}
function Run({ id, open }: { id: string; open: Open }) {
  const query = useQuery({
    queryKey: ["run", id],
    queryFn: () => api("missions/" + id, mission),
  });
  const r = query.data;
  return (
    <>
      <h2>Mission details</h2>
      <Pending query={query} />
      {r && (
        <>
          <p>
            {human(r.status)} ·{" "}
            {r.selected_agents.map(human).join(", ") || "Direct search"}
          </p>
          <FilmRows items={r.results} open={open} />
          <details>
            <summary>Execution trace</summary>
            {r.trace.map((t, i) => (
              <p key={i}>
                {human(t.node)} · {human(t.action)} · {t.elapsed_ms} ms
              </p>
            ))}
          </details>
        </>
      )}
    </>
  );
}
