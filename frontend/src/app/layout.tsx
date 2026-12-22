import type { Metadata } from "next";
import "@fontsource-variable/manrope/index.css";
import "@fontsource/barlow-condensed/latin-700.css";
import "./globals.css";
import "./discovery.css";
import "./library.css";
import "./check-in.css";
import "./taste.css";
import "./activity.css";

export const metadata: Metadata = {
  title: "CINEXIS — Personal cinema",
  description:
    "Discover films, keep a watchlist and explore your changing taste.",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
