# Validation: Deterministic audit

One or more checks per requirement. **Result** stays `not run` until the check has really been run. Failures are recorded as failures, with the output.

- **Unit** checks need no network and run in CI: `uv run pytest tests/unit`
- **Integration** checks need Databricks and run from the owner's machine: `uv run pytest tests/integration`

## Checks

| ID | Req. | Check | Type | Result |
|---|---|---|---|---|
| V1 | R1 | The profile model has no field that can hold a value, sample, minimum or maximum | Unit | pass, 2026-12-21 |
| V2 | R1, R2 | Every generated CPF, with and without punctuation, is searched for in `audit.*`, `gold.review_queue`, the logs and the report. None is found | Integration | partly run, 2026-12-21: none in `audit.*` or the output. The queue and the report don't exist until T6 |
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
| V15 | R12 | Every finding has a contract entry that exists, an article from the map, and a profile from its own run, or an inventory entry for `stale_declaration` | Integration | not run |
| V16 | R13 | A second `audit` leaves the same number of rows in the queue | Integration | not run |
| V17 | R14 | A status, name and note set by hand are unchanged after a rerun | Integration | not run |
| V18 | R15 | A test view that always fails is recorded as "not checked", the other tables are measured, and the run ends as `completed_with_gaps` | Integration | pass, 2026-12-21 |
| V19 | R16 | After `reset`, `uv run auditor day1` fills the queue with no Gemini settings present | Manual | not run |
| V20 | R17 | On a made-up set of findings, precision, recall, misses and false alarms are computed correctly | Unit | not run |
| V21 | R17 | `eval/reports/day1.md` is saved and lists every planted case and decoy | Manual | not run |
| V22 | R18 | The README has all five parts, and its commands work when copied as written | Manual | not run |

V18 creates its own test view and drops it afterwards, even if the test fails.

## Results against the ground truth

| Case | Expected | Found | Result |
|---|---|---|---|
| P1 `silver.pessoas.deficiencia` | `unprotected` | | not run |
| P2 `silver.pessoas.cpf` | `wrong_layer` | | not run |
| P3 `silver.atendimentos.obs` | `undeclared` | | not run |
| P4 `silver.pessoas.campo_07` | `undeclared` | | not run |
| P5 `gold.perfil_territorial` | `too_identifiable` | | not run |
| P6 `silver.pessoas.cpf_sha256` | `unprotected` | | not run |
| P7 `silver.familias.telefone_contato` | `stale_declaration` | | not run |
| P8 `silver.atendimentos.cod_ref` | missed on Day 1 | | not run |
| D1 `silver.pessoas.cpf_hash` | none | | not run |
| D2 `silver.atendimentos.protocolo` | none | | not run |
| D3 `silver.atendimentos.cod_equipamento` | none | | not run |

Predicted: precision 7/7, recall 7/8. Real: not run.

## Acceptance (from `spec.md`)

| Criterion | Checks | Result |
|---|---|---|
| The command fills the review queue from an empty workspace | V19 | not run |
| P1–P7 are found, and D1–D3 are not flagged | Table above | not run |
| P8 appears in the report as a miss | V21 | not run |
| A second run gives the same number of findings, and a status set by hand survives | V16, V17 | not run |
| No generated CPF in the profiles, findings, logs or report | V2 | not run |
| A table made to fail on purpose is recorded as "not checked" | V18 | not run |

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
