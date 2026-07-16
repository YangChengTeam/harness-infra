# Evidence-based evolution policy

Project evolution is append-only until promotion. Store candidates in `observations.jsonl`; generate promoted rules mechanically.

A promotable observation contains:

- a stable symptom;
- a proposed durable rule;
- concrete evidence such as a task ID, test failure, review finding, or file;
- a deterministic verification command or check.

Require three verified observations with the same fingerprint by default. Do not promote style preferences, unverified model opinions, or one-off incidents.

Prefer the strongest executable form:

1. schema or type;
2. lint/static-analysis rule;
3. deterministic unit or contract test;
4. E2E or CI gate;
5. generated instruction in `.harness/memory/rules.md`.

Keep human-authored policy separate. Never delete or weaken a quality gate during evolution. Review promoted rules through Git like code.
