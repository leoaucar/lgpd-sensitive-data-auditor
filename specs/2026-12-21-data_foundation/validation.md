# Validation: Data foundation

One or more checks per requirement. **Result** stays `not run` until the check has really been run. Failures are recorded as failures, with the output.

- **Unit** checks need no network and run in CI: `uv run pytest tests/unit`
- **Integration** checks need Databricks and run from the owner's machine: `uv run pytest tests/integration`. They use 500 people, or 10,000 with `AUDITOR_PEOPLE=10000`. The results below are at 10,000.

## Checks

| ID | Req. | Check | Type | Result |
|---|---|---|---|---|
| V1 | R1 | Every row of the platform table below is filled in | Manual | pass, 2026-12-21 |
| V2 | R2 | Two runs with the same seed and size give files with the same SHA-256. A different seed doesn't | Unit | pass, 2026-12-21 |
| V3 | R3 | Every 11-digit number in every file, including inside free text, fails the official CPF and NIS checks | Unit | pass, 2026-12-21: 0 of all 11-digit numbers at full size. With the protection switched off, the test found 1,070 |
| V4 | R3 | `br_numbers` accepts correct check digits and rejects wrong ones. Valid examples are computed in the test, never written down | Unit | pass, 2026-12-21 |
| V5 | R3 | The generator opens no file for reading and makes no network call | Unit | pass, 2026-12-21 |
| V6 | R3 | All phones use area code 23, all CEPs start with `00`, and there are no name, email or address columns | Unit | pass, 2026-12-21 |
| V7 | R4 | File names, `is_synthetic` and `DATA_NOTICE.md` carry the label | Unit | pass, 2026-12-21 |
| V8 | R4 | The catalog and every table have a comment saying the data is synthetic | Integration | pass, 2026-12-21 |
| V9 | R5 | Git tracks no data file, and `data/` is ignored | Unit | pass, 2026-12-21 |
| V10 | R6 | The files have exactly the columns in `plan.md`, with about 10,000 people | Unit | pass, 2026-12-21 |
| V11 | R7 | A second `load` leaves every Bronze row count unchanged | Integration | pass, 2026-12-21 at 10,000 people |
| V12 | R7 | Bronze personal columns are tagged | Integration | pass, 2026-12-21 |
| V13 | R8 | `cpf_hash` differs from every plain hash of the CPF, and the same CPF always gives the same token | Integration | pass, 2026-12-21 |
| V14 | R8 | A tag and a mask added by hand are still there after a second `load` | Integration | pass, 2026-12-21 |
| V15 | R8 | The owner sees real `raca_cor` values, and a different identity with temporary read access sees `***` | Integration | pass, 2026-12-21 |
| V16 | R9 | Every group in `gold.resumo_faixa_etaria` has 10 people or more | Integration | pass, 2026-12-21 |
| V17 | R10 | As the restricted identity, `SELECT` on each Bronze, Silver and vault table fails with a permission error. The owner reads the same tables | Integration | pass, 2026-12-21. It is also refused on Gold, the landing files and the HMAC key |
| V18 | R11 | Each of P1–P8 and D1–D3 is really present in the loaded data | Integration | pass, 2026-12-21 |
| V19 | R12 | Every declared column has a classification, purpose, legal basis and allowed layers. `cpf` is personal, `raca_cor` and `deficiencia` are sensitive | Unit | pass, 2026-12-21 |
| V20 | R13 | Both contracts load, and a broken one gives an error naming the file and the field | Unit | pass, 2026-12-21 |
| V21 | R14 | The import-rule test passes, and fails when a forbidden import is added | Unit | pass, 2026-12-21 |
| V22 | R15 | A test pull request with a forbidden import fails CI and can't be merged | Manual | pass, 2026-12-21: `pytest` failed on the import rule and GitHub reported the merge as blocked (PR #2) |
| V23 | R16 | Every class and function is in `docs/code-guide.md`, and links between files work | Unit | pass, 2026-12-21 |
| V24 | R16 | The README's commands work as written, from a fresh clone | Manual | pass, 2026-12-21. `load` ran from the working folder, because `.env` is never copied. In the fresh clone it stops and names the missing setting |

V15 grants temporary read access on one table and removes it afterwards, even if the test fails. V17 runs after it, so a forgotten grant would be caught.

## Platform check results (R1)

Run with `uv run scripts/platform_check.py`.

| Check | Result | Fallback used | Date |
|---|---|---|---|
| Create a catalog from SQL | pass | none | 2026-12-21 |
| Service principal with OAuth secret | pass: signs in, is refused a table and a secret without grants, and sees `***` once granted | none | 2026-12-21 |
| Secret scope and `secret()` in SQL | pass | none | 2026-12-21 |
| Built-in `hmac()` | pass | none | 2026-12-21 |
| Column mask with `session_user()` | pass: the owner sees the value, the service principal sees `***` | none | 2026-12-21 |
| `INSERT OVERWRITE` keeps tags and masks | pass | none | 2026-12-21 |
| Custom SQL function | pass | none | 2026-12-21 |
| Gemini function calling | pass, with `gemini-3.5-flash-lite` | none | 2026-12-21 |

## Acceptance (from `spec.md`)

| Criterion | Checks | Result |
|---|---|---|
| An empty workspace becomes a filled Gold layer by following the documented steps | Manual run after `reset` | pass, 2026-12-21: 61 seconds at 10,000 people |
| Running again changes no row counts and removes no tags or masks | V11, V14 | pass, 2026-12-21 |
| The restricted identity is refused, and the owner can read | V17 | pass, 2026-12-21 |
| No generated CPF or NIS is officially valid | V3 | pass, 2026-12-21 |
| Every planted case is present | V18 | pass, 2026-12-21 |

## Deviations

None yet.
