# Validation: Deterministic audit

One or more checks per requirement. **Result** stays `not run` until the check has really been run. Failures are recorded as failures, with the output.

- **Unit** checks need no network and run in CI: `uv run pytest tests/unit`
- **Integration** checks need Databricks and run from the owner's machine: `uv run pytest tests/integration`

## Checks

| ID | Req. | Check | Type | Result |
|---|---|---|---|---|
| V1 | R1 | The profile model has no field that can hold a value, sample, minimum or maximum | Unit | pass, 2026-12-21 |
| V2 | R1, R2 | Every generated CPF, with and without punctuation, is searched for in `audit.*`, `gold.review_queue`, the logs and the report. None is found | Integration | pass, 2026-12-21. The search was first shown to find a planted CPF |
| V3 | R2 | A query that fails on a known value gives an error and a traceback without that value | Unit | pass, 2026-12-21 |
| V4 | R3 | A name not in the inventory is refused. A column name containing a backtick and SQL is quoted and has no effect | Unit | pass, 2026-12-21 |
| V5 | R4 | The profile of a masked column gives the same distinct count as Bronze. If the mask applies to the profiler, the table is "not checked" | Integration | pass, 2026-12-21, for `raca_cor` and `obs` |
| V6 | R5 | Valid CPFs with and without punctuation are recognized. Wrong check digits and repeated digits are rejected | Unit | pass, 2026-12-21 |
| V7 | R5 | On 100,000 random 11-digit numbers from a fixed seed, between 0.9% and 1.1% pass the check, and the column isn't flagged | Unit | pass, 2026-12-21 |
| V8 | R5 | Just under and exactly at each threshold: 79% and 80%, 4 and 5 matches, 9% and 10% of candidates | Unit | pass, 2026-12-21 |
| V9 | R5, R6 | The Python and SQL checks agree on every test case, with offsets 0 and 1 | Integration | pass, 2026-12-21. For 45 bases, all 100 endings were tried with both offsets |
| V10 | R7 | Common phone formats in text are recognized, and a plain 11-digit number isn't | Unit | pass, 2026-12-21 |
| V11 | R8 | Plain MD5, SHA-1 and SHA-256 hashes of known CPFs match, and HMAC values don't | Integration | pass, 2026-12-21 |
| V12 | R9 | Groups of 9 and 10 fall on the right side, and a missing value counts as its own value | Integration | pass, 2026-12-21 |
| V13 | R10 | Each of the five finding types has a case that triggers it and one that doesn't | Unit | pass, 2026-12-21 |
| V14 | R11 | A column in the wrong layer that is also unprotected gives only `wrong_layer` | Unit | pass, 2026-12-21 |
| V15 | R12 | Every finding has a contract entry that exists, an article from the map, and a profile from its own run, or an inventory entry for `stale_declaration` | Integration | pass, 2026-12-21 |
| V16 | R13 | A second `audit` leaves the same number of rows in the queue | Integration | pass, 2026-12-21 |
| V17 | R14 | A status, name and note set by hand are unchanged after a rerun | Integration | pass, 2026-12-21 |
| V18 | R15 | A test view that always fails is recorded as "not checked", the other tables are measured, and the run ends as `completed_with_gaps` | Integration | pass, 2026-12-21 |
| V19 | R16 | After `reset`, `uv run auditor day1` fills the queue with no Gemini settings present | Manual | partly run, 2026-12-21: `day1` ran in 82 seconds and filled the queue with no Gemini settings, but over an existing workspace. Still to run after `reset` |
| V20 | R17 | On a made-up set of findings, precision, recall, misses and false alarms are computed correctly | Unit | pass, 2026-12-21 |
| V21 | R17 | `eval/reports/day1.md` is saved and lists every planted case and decoy | Manual | pass, 2026-12-21 |
| V22 | R18 | The README has all five parts, and its commands work when copied as written | Manual | partly run, 2026-12-21: all five parts are there, and `day1` works through the bucket. Still to copy the commands from a fresh start, with `--source local` |

V18 creates its own test view and drops it afterwards, even if the test fails.

## Results against the ground truth

| Case | Expected | Found | Result |
|---|---|---|---|
| P1 `silver.pessoas.deficiencia` | `unprotected` | `unprotected` | pass |
| P2 `silver.pessoas.cpf` | `wrong_layer` | `wrong_layer` | pass |
| P3 `silver.atendimentos.obs` | `undeclared` | `undeclared` | pass |
| P4 `silver.pessoas.campo_07` | `undeclared` | `undeclared` | pass |
| P5 `gold.perfil_territorial` | `too_identifiable` | `too_identifiable` | pass |
| P6 `silver.pessoas.cpf_sha256` | `unprotected` | `unprotected` | pass |
| P7 `silver.familias.telefone_contato` | `stale_declaration` | `stale_declaration` | pass |
| P8 `silver.atendimentos.cod_ref` | missed on Day 1 | nothing | missed, as expected |
| D1 `silver.pessoas.cpf_hash` | none | nothing | pass |
| D2 `silver.atendimentos.protocolo` | none | nothing | pass |
| D3 `silver.atendimentos.cod_equipamento` | none | nothing | pass |

Predicted: precision 7/7, recall 7/8. Real, 2026-12-21 at 10,000 people: precision 7/7, recall 7/8, no false alarms. No threshold was changed to get there.

## Acceptance (from `spec.md`)

| Criterion | Checks | Result |
|---|---|---|
| The command fills the review queue from an empty workspace | V19 | not run from empty. See V19 |
| P1–P7 are found, and D1–D3 are not flagged | Table above | pass, 2026-12-21 |
| P8 appears in the report as a miss | V21 | pass, 2026-12-21 |
| A second run gives the same number of findings, and a status set by hand survives | V16, V17 | pass, 2026-12-21 |
| No generated CPF in the profiles, findings, logs or report | V2 | pass, 2026-12-21 |
| A table made to fail on purpose is recorded as "not checked" | V18 | pass, 2026-12-21 |

## Threshold changes

None. Any change is recorded here with its reason.

## Deviations

Small differences from `plan.md`, none of which changes a requirement:

- **Audit tables:** the columns are called `table_name` and `column_name`, because `table` and `column` would need quotes in every query. `audit.profiles` has one extra row per table, with an empty `column_name`, for the row count and the smallest group.
- **Queries per table:** a table with masked columns takes one more query (the mask check), and so does a Gold table with a group rule.
- **Phones:** a landline needs its area code. Without that, `2025-2026` would be a phone.
- **`evaluate()` also takes the run ID,** because a `stale_declaration` has to name the inventory it was checked against.
- **`wrong_layer` on a table that wasn't measured** points to the inventory, because there is no profile. The finding only depends on the column existing.
- **V9 and real CPFs:** testing offset 0 needs numbers that pass the official rule. Only their first 9 digits are sent, and Databricks tries every ending, so no complete number is sent.
