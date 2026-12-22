import { z } from "zod";
export const filmSchema = z.object({
  tmdb_id: z.number().int().positive(),
  title: z.string().min(1),
  release_year: z.number().nullish(),
  poster_url: z.string(),
  overview: z.string().nullish(),
  runtime_minutes: z.number().nullish(),
  genres: z.array(z.string()).optional(),
  directors: z.array(z.string()).optional(),
  cast: z.array(z.string()).optional(),
  backdrop_url: z.string().nullish(),
  original_language: z.string().nullish(),
  original_title: z.string().nullish(),
  explanation: z.string().optional(),
  fit_label: z.string().optional(),
  coverage: z.number().optional(),
  caution: z.string().nullish(),
  evidence: z.array(z.string()).optional(),
});
export type Film = z.infer<typeof filmSchema>;
function film(
  tmdb_id: number,
  title: string,
  release_year: number,
  runtime_minutes: number,
  genres: string,
  director: string,
  overview: string,
  backdrop?: string,
): Film {
  return {
    tmdb_id,
    title,
    release_year,
    runtime_minutes,
    genres: genres.split(", "),
    directors: [director],
    overview,
    poster_url: "/film/" + (tmdb_id === 693134 ? "dunep" : tmdb_id) + ".jpg",
    backdrop_url: backdrop ? "/film/" + backdrop + ".jpg" : null,
  };
}
export const spotlight = [
  film(
    693134,
    "Dune: Part Two",
    2024,
    166,
    "Sci-Fi, Adventure",
    "Denis Villeneuve",
    "Paul Atreides unites with Chani and the Fremen on a path of revenge against the conspirators who destroyed his family.",
    "paul4",
  ),
  film(
    335984,
    "Blade Runner 2049",
    2017,
    164,
    "Sci-Fi, Mystery",
    "Denis Villeneuve",
    "A discovery in the California dust sends Officer K in search of a blade runner who vanished thirty years ago.",
    "k2",
  ),
  film(
    157336,
    "Interstellar",
    2014,
    169,
    "Sci-Fi, Drama",
    "Christopher Nolan",
    "With the harvest failing on Earth, a pilot leaves his children behind for a journey beyond the solar system.",
    "inter",
  ),
  film(
    438631,
    "Dune",
    2021,
    155,
    "Sci-Fi, Adventure",
    "Denis Villeneuve",
    "A young heir crosses the galaxy to a desert planet where the most precious substance in the universe lies beneath the sand.",
    "dune3",
  ),
];
export const shelf = [
  spotlight[1],
  film(
    872585,
    "Oppenheimer",
    2023,
    180,
    "Drama, History",
    "Christopher Nolan",
    "A theoretical physicist assembles a secret laboratory in the desert and faces the consequences of its work.",
  ),
  film(
    496243,
    "Parasite",
    2019,
    133,
    "Thriller, Drama",
    "Bong Joon Ho",
    "A tutoring job opens a door into a wealthy household. Soon the rest of the tutor’s family wants in.",
  ),
  film(
    313369,
    "La La Land",
    2016,
    128,
    "Romance, Music",
    "Damien Chazelle",
    "An aspiring actor and a jazz pianist keep crossing paths in Los Angeles as their careers pull them in different directions.",
  ),
  spotlight[2],
  film(
    414906,
    "The Batman",
    2022,
    176,
    "Crime, Mystery",
    "Matt Reeves",
    "A string of coded messages leads Gotham’s masked detective deep into the city’s political past.",
  ),
  film(
    329865,
    "Arrival",
    2016,
    116,
    "Sci-Fi, Drama",
    "Denis Villeneuve",
    "A linguist must find a way to communicate with the visitors inside twelve mysterious spacecraft.",
  ),
  film(
    244786,
    "Whiplash",
    2014,
    107,
    "Drama, Music",
    "Damien Chazelle",
    "A conservatory drummer discovers the cost of winning the approval of a relentless conductor.",
  ),
  film(
    27205,
    "Inception",
    2010,
    148,
    "Sci-Fi, Action",
    "Christopher Nolan",
    "A thief who steals secrets from dreams gets an offer that requires planting an idea instead.",
  ),
  film(
    155,
    "The Dark Knight",
    2008,
    152,
    "Action, Crime",
    "Christopher Nolan",
    "A criminal with a taste for chaos tests a fragile alliance against organized crime in Gotham.",
  ),
  film(
    603,
    "The Matrix",
    1999,
    136,
    "Sci-Fi, Action",
    "Lana and Lilly Wachowski",
    "A programmer follows a stranger to the edge of the reality he knows.",
  ),
  film(
    76341,
    "Mad Max: Fury Road",
    2015,
    121,
    "Action, Adventure",
    "George Miller",
    "Furiosa steers a war rig into the wasteland with a tyrant’s entire army in pursuit.",
  ),
  film(
    569094,
    "Spider-Man: Across the Spider-Verse",
    2023,
    140,
    "Animation, Adventure",
    "Joaquim Dos Santos, Kemp Powers and Justin K. Thompson",
    "Miles Morales finds himself at odds with a society of heroes drawn from across the multiverse.",
  ),
  film(
    680,
    "Pulp Fiction",
    1994,
    154,
    "Crime, Drama",
    "Quentin Tarantino",
    "Two hitmen, a boxer and a pair of diner thieves collide across a few strange days in Los Angeles.",
  ),
];
export const catalogue = [spotlight[0], spotlight[3], ...shelf];
export function imageUrl(value?: string | null) {
  return value &&
    (/^\/film\/[\w-]+\.jpg$/.test(value) ||
      /^https:\/\/image\.tmdb\.org\/t\/p\/(w\d+|original)\/[\w.-]+$/.test(
        value,
      ))
    ? value
    : undefined;
}
export function duration(n?: number | null) {
  return n
    ? [n >= 60 ? Math.floor(n / 60) + "h" : "", n % 60 ? (n % 60) + "m" : ""]
        .filter(Boolean)
        .join(" ")
    : null;
}
export function human(text: string) {
  return text.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());
}
export function toggle(items: string[], item: string) {
  return items.includes(item)
    ? items.filter((i) => i !== item)
    : [...items, item];
}
export function localSearch(q: string) {
  return catalogue.filter((f) =>
    f.title.toLowerCase().includes(q.trim().toLowerCase()),
  );
}
