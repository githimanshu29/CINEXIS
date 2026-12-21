---
name: cinexis-design
description: Design, extend or review CINEXIS discovery, library, viewing check-ins, taste profile and activity screens in this repository. Use for visual identity, interaction design and UI contract decisions.
---

# CINEXIS design

Read the relevant experience in CINEXIS-SLICE-1.md and inspect the current frontend/src/features component before changing the interaction. Treat this first implementation as a working direction that can evolve with the owner.

* Discover feels like a film programme. Let one still fill the opening frame. Protect the face and reserve darkness for copy. Use the title artwork as the focal point, a quiet metadata row and one warm primary action. Keep the first shelf within reach.
* Start with the ink, paper, accent and edge variables in frontend/src/app/globals.css. Manrope carries the controls, Barlow Condensed carries film titles lacking artwork. Preserve the circular cutout play mark. Use orange for action, selection and small orientation cues.
* A spotlight change moves the artwork and title together. Keep navigation and buttons steady. Scope GSAP changes to the component, revert interrupted sequences and honour reduced motion. Prefer direct response for frequent actions.
* Keep curated and mission selections distinct. Display fit, coverage, explanations and trace events only from actual API data. An unknown fit is a valid result. The local watchlist is separate from history and mission receipts.
* Check-ins hide forecasts, respect the options returned for the current viewing, allow early exit and attach corrections to the right version. Avoid inferring taste from missing answers.
* Review at desktop and phone widths, with keyboard, no motion, long titles, unavailable artwork, unavailable service and partial results. Keep tests synthetic. Follow AGENTS.md for learning guides.