"use client";
import { useRef, useState } from "react";
import {
  ArrowUpRight,
  Check,
  ChevronLeft,
  ChevronRight,
  Plus,
  Sparkles,
} from "lucide-react";
import gsap from "gsap";
import { useGSAP } from "@gsap/react";
import { spotlight, type Film, duration } from "@/lib/films";
gsap.registerPlugin(useGSAP);

export function Meta({ film }: { film: Film }) {
  const info = [
    film.release_year,
    duration(film.runtime_minutes),
    film.genres?.join(" / ") ?? film.original_language?.toUpperCase(),
  ].filter(Boolean);
  return (
    <div className="meta">
      {info.map((i) => (
        <span key={i}>{i}</span>
      ))}
    </div>
  );
}

function Title({ index }: { index: number }) {
  return (
    <h1 aria-label={spotlight[index].title}>
      {index === 0 || index === 3 ? (
        <span className="sand" aria-hidden>
          <svg
            viewBox="0 0 452 84"
            fill="none"
            stroke="currentColor"
            strokeWidth="7"
          >
            <path d="M4 5h39a37 37 0 0 1 0 74H4M128 4v38a37 37 0 0 0 74 0V4M250 80V42a37 37 0 0 1 74 0v38M372 79h76" />
            <circle cx="410" cy="15" r="8" stroke="none" fill="currentColor" />
          </svg>
          {index === 0 && <span>Part Two</span>}
        </span>
      ) : (
        spotlight[index].title
      )}
    </h1>
  );
}

type Props = {
  open: (f: Film) => void;
  saved: Film[];
  save: (f: Film) => void;
};
export function Spotlight({ open, saved, save }: Props) {
  const [index, change] = useState(0);
  const film = spotlight[index],
    active = saved.some((s) => s.tmdb_id === film.tmdb_id);
  const container = useRef<HTMLElement>(null);
  const touch = useRef<[number, number] | null>(null);
  const direction = useRef(0);
  function go(next: number, dir: number) {
    direction.current = dir;
    change((next + spotlight.length) % spotlight.length);
  }
  useGSAP(
    () => {
      const motion = gsap.matchMedia();
      motion.add("(prefers-reduced-motion: no-preference)", () => {
        const dir = direction.current;
        gsap
          .timeline({ defaults: { ease: "power3.out" } })
          .fromTo(
            ".current-still",
            { scale: 1.055, xPercent: dir * 1.5, opacity: dir ? 0.45 : 1 },
            { scale: 1, xPercent: 0, opacity: 1, duration: 0.76 },
          )
          .fromTo(
            "h1",
            { opacity: dir ? 0 : 1, x: 16 * dir },
            { opacity: 1, x: 0, duration: 0.32 },
            0,
          )
          .fromTo(
            ".copy",
            { opacity: dir ? 0.15 : 1, y: dir ? 6 : 0 },
            { opacity: 1, y: 0, duration: 0.24 },
            0.055,
          );
      });
      return () => motion.revert();
    },
    { scope: container, dependencies: [index], revertOnUpdate: true },
  );
  return (
    <section
      className={"spot spot-" + index}
      aria-label="Film spotlight"
      aria-roledescription="carousel"
      ref={container}
      onKeyDown={(e) => {
        if (e.key === "ArrowRight") go(index + 1, 1);
        if (e.key === "ArrowLeft") go(index - 1, -1);
      }}
      onTouchStart={(e) => {
        touch.current =
          e.touches.length === 1
            ? [e.touches[0].clientX, e.touches[0].clientY]
            : null;
      }}
      onTouchEnd={(e) => {
        if (!touch.current) return;
        const dx = touch.current[0] - e.changedTouches[0].clientX,
          dy = touch.current[1] - e.changedTouches[0].clientY;
        touch.current = null;
        if (Math.abs(dx) > 55 && Math.abs(dx) > 2 * Math.abs(dy))
          go(index + Math.sign(dx), Math.sign(dx));
      }}
    >
      <div className="stills" aria-hidden>
        {spotlight.map((s, i) => (
          <div
            className={index === i ? "current-still" : ""}
            key={s.tmdb_id}
            style={{ backgroundImage: "url(" + s.backdrop_url + ")" }}
          />
        ))}
      </div>
      <div className="spot-info">
        <div className="label">
          <Sparkles size={16} strokeWidth={1.8} /> Film spotlight
        </div>
        <div aria-live="polite" aria-atomic="true">
          <Title index={index} />
          <div className="copy">
            <Meta film={film} />
            <p>{film.overview}</p>
          </div>
        </div>
        <div className="actions">
          <button className="primary" onClick={() => open(film)}>
            Explore film <ArrowUpRight size={20} />
          </button>
          <button
            className="secondary"
            aria-pressed={active}
            onClick={() => save(film)}
          >
            {active ? <Check /> : <Plus />}
            {active ? "In watchlist" : "Watchlist"}
          </button>
        </div>
      </div>
      <div className="controls">
        <span>0{index + 1}</span>
        <div className="steps">
          {spotlight.map((s, i) => (
            <button
              aria-label={"Show " + s.title}
              aria-current={i === index}
              key={s.tmdb_id}
              onClick={() => go(i, i > index ? 1 : -1)}
            />
          ))}
        </div>
        <span className="total">04</span>
        <button
          className="round"
          aria-label="Previous spotlight"
          onClick={() => go(index - 1, -1)}
        >
          <ChevronLeft />
        </button>
        <button
          className="round"
          aria-label="Next spotlight"
          onClick={() => go(index + 1, 1)}
        >
          <ChevronRight />
        </button>
      </div>
    </section>
  );
}
