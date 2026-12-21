# Tasks: Deterministic audit

Start only when `data_foundation` is `done`. Do them in order, one at a time. Each ends with its checks from `validation.md` and a list of its `REVIEW:` points.

## T4. Measuring and recognizing

**Covers:** R1, R2, R3, R4, R5, R6, R7, R8, R9, R15

- [x] Write the Python detectors, with tests first.
- [x] Write the SQL functions and the test that compares them with Python.
- [x] Create the `audit` tables.
- [x] Write the inventory, the protection checker and the profiler.
- [x] Turn Databricks errors into `QueryFailed`, without the original message.
- [x] Record tables that fail as "not checked".

**Done when:** the Python and SQL checks agree on every test case, no generated CPF appears in `audit.*` or the logs, and a table that fails on purpose doesn't stop the others.

**REVIEW:**
- The CPF check digits and the thresholds, including why one match proves nothing.
- How names are checked and quoted.
- Why the original error message is dropped.
- The smallest-group query and missing values.

## T5. Rules

**Covers:** R10, R11, R12

- [x] Write `policy/rule_article_map.yaml` from the approved mapping.
- [x] Write `evaluate()`, one small function per finding type.
- [x] Write one test that should find something and one that shouldn't, for each type.

**Done when:** every finding type has both tests, and every finding has a contract reference, an article and its evidence.

**REVIEW:**
- The order of the rules, and why `wrong_layer` wins over `unprotected`.
- The mapping from findings to LGPD articles.
- Which columns count as quasi-identifiers.

## T6. Review queue, evaluation and README

**Covers:** R13, R14, R16, R17, R18

- [x] Create `gold.review_queue`, and let the restricted identity read it.
- [x] Write the sink with its single `MERGE`.
- [x] Write the evaluation and the report.
- [x] Connect everything in `auditor day1`.
- [x] Complete the README, started in `data_foundation`: results, limitations and the audit commands.
- [x] Write `docs/learning/day1.md`.

**Done when:** every acceptance check in `validation.md` has been run and recorded.

**REVIEW:**
- The `MERGE` key, and what a rerun may and may not change.
- What happens if a run stops halfway.
- What precision and recall mean on such a small set.

## Closing the spec

- [ ] Run every check in `validation.md` at full size and record the real results.
- [ ] Owner accepts, and the status becomes `done`.

## If Day 1 runs long

Cut in this order: the Terraform section of the README, then phone detection. P3 is still found through its CPFs. Never cut T0, the rerun test or the evaluation.
