# Slice 1 development run

Scope is the [rating-1 and cinema-1 protocols](PROTOCOL.md) on synthetic examples. Reproduce with `uv run --locked python -m app.evaluation` from backend. There were no external calls. These measurements do not use personal ratings or held-out discovery cases.

## Rating error

| Method | Scored films | MAE in rating points |
|---|---:|---:|
| Raw audience | 8 | 1.0000 |
| Calibrated audience | 8 | 1.0711 |
| Ridge with personal fit | 8 | 0.6397 |
| Zero-shot LLM | 0 | Unavailable. No frozen ratings. |

Every available method scored the same eight fixtures. The mean paired error difference for Ridge minus calibrated is −0.4314. Omitting a single error without refitting gives a range from −0.5867 to −0.3518. This range is descriptive. Row 108 is a counterexample. Ridge estimated 9.271 for an 8, while calibration estimated 8.615. The other seven rows favor Ridge.

The sample deliberately pairs different pacing with different ratings at the same audience score. All check-ins choose slow. Reversing that preference for every row leaves Ridge MAE unchanged because the fitted coefficient can reverse sign. A model can exploit a useful feature without establishing that the inferred preference is correct. The eight-row demonstration cannot validate personal prediction or discovery.

## Development retrieval

Each cell shows relevant hits / returned films. Time in milliseconds is one local observation for direct and routed execution. The raw JSON also lists reference checks, tool execution and coverage.

| Case | Direct | Routed | Time direct / routed | Diagnosis |
|---|---:|---:|---|---|
| D01 | 3/3 | 3/3 | 31.1 / 21.1 | Exact Korean runtime filter. Both bypassed agents. |
| D02 | 3/3 | 3/3 | 18.2 / 20.7 | Both recognized the same investigative tags. |
| D03 | 2/2 | 2/2 | 18.0 / 18.9 | Both matched the two relationship tags. |
| D04 | 1/5 | 4/4 | 19.7 / 18.5 | Strictly below-median votes admitted 307, 308 and 309 beyond the direct top five. This rubric rewards that same heuristic. |
| D05 | 1/3 | 1/2 | 20.5 / 18.8 | Routing removed 309. Genre alone still admitted 305 outside the narrow rubric. |
| D06 | 0/0 | 0/0 | 18.1 / 18.5 | Correct abstention. Excluding 308 left no supported English speculation match. |
| D07 | 0/0 | 0/0 | 20.8 / 17.3 | Correct empty response. No known year meets the bound. |
| D08 | 1/1 | 1/1 | 21.5 / 19.3 | Watched, excluded and unverified runtime films stayed out. |
| D09 | 2/5 | 2/5 | 20.9 / 19.3 | Both missed 308. With no personal observations all scores tied. The ID tie-break put 303, 304 and 305 ahead of it. |
| D10 | 3/5 | 3/5 | 20.0 / 19.4 | Genre selection retained 303 and the thinly described 306 even though neither supported the softer themes. |

Direct returned 27 valid cards with 16 relevant hits. Routed returned 25 valid cards with 19 hits. Across the ten cases both executed the expected policy sets, met all hard constraints and returned zero unknown catalogue references. Both made 98 fixture reads. The three-hit difference comes entirely from D04. Removing that case leaves 15 hits for each method. The single timings are sensitive to startup and execution order. No speed or quality advantage has been established.

The fixture, rubric and policies share an author. The nine-film dataset, explicit structured routing, synthetic relevance and absence of a live catalogue limit generalization. Keep this run separate from the final evaluation.
