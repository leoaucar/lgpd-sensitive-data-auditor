# Validation: Deterministic audit

One or more checks per requirement. **Result** stays `not run` until the check has really been run. Failures are recorded as failures, with the output.

- **Unit** checks need no network and run in CI: `uv run pytest tests/unit`
- **Integration** checks need Databricks and run from the owner's machine: `uv run pytest tests/integration`

## Checks

| ID | Req. | Check | Type | Result |
|---|---|---|---|---|
| V1 | R1 | The profile model has no field that can hold a value, sample, minimum or maximum | Unit | not run |
| V2 | R1, R2 | Every generated CPF, with and without punctuation, is searched for in `audit.*`, `gold.review_queue`, the logs and the report. None is found | Integration | not run |
| V3 | R2 | A query that fails on a known value gives an error and a traceback without that value | Unit | not run |
| V4 | R3 | A name not in the inventory is refused. A column name containing a backtick and SQL is quoted and has no effect | Unit | not run |
| V5 | R4 | The profile of a masked column gives the same distinct count as Bronze. If the mask applies to the profiler, the table is "not checked" | Integration | not run |
| V6 | R5 | Valid CPFs with and without punctuation are recognized. Wrong check digits and repeated digits are rejected | Unit | not run |
| V7 | R5 | On 100,000 random 11-digit numbers from a fixed seed, between 0.9% and 1.1% pass the check, and the column isn't flagged | Unit | not run |
| V8 | R5 | Just under and exactly at each threshold: 79% and 80%, 4 and 5 matches, 9% and 10% of candidates | Unit | not run |
| V9 | R5, R6 | The Python and SQL checks agree on every test case, with offsets 0 and 1 | Integration | not run |
| V10 | R7 | Common phone formats in text are recognized, and a plain 11-digit number isn't | Unit | not run |
| V11 | R8 | Plain MD5, SHA-1 and SHA-256 hashes of known CPFs match, and HMAC values don't | Integration | not run |
| V12 | R9 | Groups of 9 and 10 fall on the right side, and a missing value counts as its own value | Integration | not run |
| V13 | R10 | Each of the five finding types has a case that triggers it and one that doesn't | Unit | not run |
| V14 | R11 | A column in the wrong layer that is also unprotected gives only `wrong_layer` | Unit | not run |
| V15 | R12 | Every finding has a contract entry that exists, an article from the map, and a profile from its own run, or an inventory entry for `stale_declaration` | Integration | not run |
| V16 | R13 | A second `audit` leaves the same number of rows in the queue | Integration | not run |
| V17 | R14 | A status, name and note set by hand are unchanged after a rerun | Integration | not run |
| V18 | R15 | A test view that always fails is recorded as "not checked", the other tables are measured, and the run ends as `completed_with_gaps` | Integration | not run |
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

None yet.
