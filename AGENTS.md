# CINEXIS engineering documentation

Maintain the private learning guides alongside each substantial implementation or behaviour change. Keep the product code in its existing application folders. Respect the user's current scope.

- Before writing private material, confirm `git check-ignore -v explain/learning-progress.md` succeeds and `git ls-files -- explain` returns no tracked files. Keep the entire `explain/` tree local. Never stage it, copy private content to public documentation, or include credentials or real viewing history.
- Read the existing guide and trace the actual source, migrations and tests. Update the guide in place and correct earlier chapters affected by the change. Distinguish implemented behaviour, design choices, limitations and future plans.
- Write for a developer familiar with Express and new to Python. Explain each new library or language construct at its first meaningful use. Show its inputs, outputs, lifetime, internals relevant here, selection rationale, alternatives and a failure case. Link directly to the code and relevant primary references.
- Follow one realistic synthetic example from request through validation, controller, service, repository or external calls, state transitions and response. Include short annotated snippets, before/after values, a diagram or table when useful, debugging steps and an exercise with expected results.
- Maintain `explain/db/` for every schema or persistence change. Update the ER diagram, field types, defaults, nullability, keys, indexes, constraints, migration effects, related example rows, queries and transaction or concurrency behaviour. Separate API validation from database enforcement.
- Update `explain/learning-progress.md` and the relevant interview bank with a short verbal answer, technical follow-ups, counterexamples and evidence from project tests. Cross-link the chapters.
- Verify relative links, example results and named tests. Use synthetic fixtures or disposable databases for write exercises. Report what was verified and what remains untested. Documentation-only tasks should leave runtime behaviour unchanged.
