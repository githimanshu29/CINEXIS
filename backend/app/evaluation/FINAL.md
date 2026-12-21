# Slice 1 reserved retrieval results

The [ten reserved requests](reserved.json) were scored once under [cinema-1](PROTOCOL.md) using the existing direct and routed paths in [the evaluator](development.py). The [raw record](FINAL.json) preserves the IDs, misses, reference checks, policy calls, fixture reads and timings. This set is now spent. Use a fresh unseen set for another held-out comparison.

**Both methods found 12 of 13 relevant film–request pairs.** Routing returned three fewer off-rubric cards, all from H04 and H05. It found no extra relevant film. The [development gain](DEVELOPMENT.md) of three relevant hits did not recur.

Each cell counts relevant cards / cards returned. The two empty cases had no eligible candidates.

| Case | Direct | Routed | What happened |
|---|---:|---:|---|
| H01 | 2/2 | 2/2 | Both found 307 and 308 with the English language and year filters alone. |
| H02 | 1/1 | 1/1 | Both recognized 307 as an investigation while excluding 301. |
| H03 | 1/1 | 1/1 | Both accepted the dystopia evidence for 304. |
| H04 | 2/4 | 2/2 | Hidden Gems kept 301 and 309. Filtering out 304 and 305 exactly matched the vote-count rubric but halved coverage of allowed films. |
| H05 | 1/3 | 1/2 | Both found 307. Routing removed 308 but retained 302. Thriller membership alone could earn a nomination even though the rubric rewards low recognition. |
| H06 | 0/0 | 0/0 | Neither supplied an unsupported Korean spectacle match. |
| H07 | 0/0 | 0/0 | No French candidate to inspect. No specialist executed. |
| H08 | 1/1 | 1/1 | Only 308 passed runtime, exclusion and viewing constraints. |
| H09 | 2/5 | 2/5 | Both found 301 and 308. Routing exchanged 305 for 309. The only unique routed discovery missed the rubric. Both retained 304 and 307 outside the rubric. |
| H10 | 2/5 | 2/5 | Both found 303 and 304. Tied scores put lower IDs 302, 305 and 306 ahead of relevant 308 at the five-card cutoff. |

| Check | Direct | Routed |
|---|---:|---:|
| Relevant / returned | 12/22 (54.5%) | 12/19 (63.2%) |
| Off rubric | 10 | 7 |
| Hard violations / unsupported references | 0 / 0 | 0 / 0 |
| Expected policy sets | 10/10 | 10/10 |
| Fixture reads / external calls | 97 / 0 | 97 / 0 |
| Sum of elapsed milliseconds | 211.758 | 205.158 |

**Interpretation.** The smaller lists improved the fraction of returned cards matching these particular labels. A broad nomination can still outrank the requested theme when compatibility is unknown. H09 shows why novelty needs a separate relevance check. Timing is one sequential observation per method per case. The nine fictional films repeat across cases, the same author defined rubrics and policies, and the router receives structured selections with no taste history. These results cannot establish a speed advantage, natural-language understanding, personalized enjoyment or real-world discovery quality.

See the [backend audit](../../SLICE-1-AUDIT.md) for recovery and remaining work.
