# Spec: Deterministic audit

- **Status:** implementing
- **Created:** 2026-12-21
- **Day:** 1, tasks T4–T6
- **Depends on:** `2026-12-21-data_foundation`
- **Next spec:** `agent_enrichment` (Day 2, written after this one is validated)

## Problem

A data contract says how sensitive data should be handled, but nobody checks every column by hand. Mismatches go unnoticed: a CPF in a free-text field, a missing mask, a group so small that it identifies someone.

## Goal

One command compares the Silver and Gold layers with the contract and fills a review queue with explained, cited findings. It uses no LLM, and its accuracy is measured against the ground truth.

## In scope

- Measuring tables without exposing their values.
- Recognizing CPFs, phones, reversible hashes and small groups.
- The five finding types, the review queue and the evaluation report.
- The first README.

## Out of scope

- The AI agent, written explanations and proposed fixes (Day 2).
- Comparing runs over time: new, open and resolved (Day 2).
- Scanning Bronze (Phase 2). Raw data is expected there, and scanning it would report each problem twice.
- Applying any fix. That is always a human's job.

## Requirements

### Measuring
- **R1. Aggregates only.** Profiles hold counts, rates, text lengths and character shapes for short columns. They never hold samples, minimum or maximum values, or any raw value.
- **R2. Nothing leaks through errors.** Logs and error records name the table and the kind of error, never its content.
- **R3. Safe queries.** Only tables and columns known to the catalog can be queried, and unusual names can't change what a query does.
- **R4. Sees the real data.** The profiling identity isn't affected by column masks. Otherwise, masked columns would hide problems.

### Recognizing
- **R5. CPF.** Recognized by format and check digits, with or without punctuation. About 1 in 100 random 11-digit numbers passes the check, so a few matches are not enough:
  - In a structured column, at least 80% of values must be valid.
  - In free text, there must be at least 5 valid CPFs, and at least 10% of the candidates must be valid.
  - Numbers with one repeated digit are rejected.
- **R6. Works beyond the demo.** The same detector recognizes real CPFs, through a setting, and the demo's deliberately invalid ones.
- **R7. Phone.** Brazilian phone numbers are recognized in free text.
- **R8. Reversible hashes.** A plain hash of a CPF is recognized as reversible. A keyed hash (HMAC) is not flagged.
- **R9. Small groups.** For Gold tables, the auditor finds the smallest group for the quasi-identifiers in the contract. The minimum allowed is 10. A missing value counts as its own value.

### Findings
- **R10. Five types.**
  - `undeclared`: personal data found that the contract doesn't declare.
  - `unprotected`: declared, but the required tag, mask or keyed hash is missing or ineffective.
  - `wrong_layer`: found in a layer where the contract doesn't allow it.
  - `too_identifiable`: a group smaller than the minimum.
  - `stale_declaration`: declared, but the column no longer exists.
- **R11. One finding per problem.** If a column is both in the wrong layer and unprotected, only `wrong_layer` is reported.
- **R12. Traceable.** Every finding names the contract entry, an LGPD article and the measurement behind it. A `stale_declaration` has no measurement, so it points to the column inventory instead.

### Review queue
- **R13. Safe reruns.** Running again updates existing findings and creates no duplicates.
- **R14. Human decisions win.** A status set by a person is never changed by a rerun.
- **R15. Partial failure is visible.** If one table can't be measured, the others still are, and the failed table is recorded as "not checked". It is never treated as clean.

### Results
- **R16. One command.** `uv run auditor day1` goes from generated data to a filled queue, with no LLM credentials.
- **R17. Measured accuracy.** A saved report gives precision and recall against the ground truth and lists every miss and false alarm.
- **R18. README v1.** What the project does, a diagram, how to run it, the results and the limitations.

## Acceptance

`validation.md` will hold one check per requirement. The spec is done when:

- [ ] The command fills the review queue from an empty workspace.
- [ ] P1–P7 are found, and D1–D3 are not flagged.
- [ ] P8 appears in the report as a miss.
- [ ] A second run gives the same number of findings, and a status I set by hand survives.
- [ ] A search for every generated CPF finds none in the profiles, findings, logs or report.
- [ ] A table made to fail on purpose is recorded as "not checked".

**Expected result:** precision 7/7 and recall 7/8. This is a prediction to test, not a target to tune towards.

## Risks

- **Thresholds fitted to our own data.** They are fixed here, before the code exists. If one changes, `validation.md` records the reason.
- **A small planted dataset proves the method, not real-world accuracy.** The README says so.
- **The hash check has a limit.** It can't tell whether an HMAC key has leaked.
- **The profiling identity is powerful,** because it reads unmasked data. It stays separate from the agent's identity.

## Decisions (owner, 2026-12-21)

1. **Minimum group size (R9)** is 10 for every Gold table in the MVP.
2. **The mapping from findings to LGPD articles (R12)** is proposed in `plan.md` and reviewed by the owner.
