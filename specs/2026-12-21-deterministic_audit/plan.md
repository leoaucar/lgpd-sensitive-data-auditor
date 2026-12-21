# Plan: Deterministic audit

How we build what `spec.md` asks for. Requirement numbers (R1, R2...) refer to that file.

## Flow

```
information_schema ─► inventory ──► audit.column_inventory ─┐
silver, gold ───────► profiler ───► audit.profiles ─────────┤
                          └───────► audit.table_coverage    ▼
contracts/*.yaml ───────────────────────────────────► evaluate() ─► gold.review_queue
                                                                          │
eval/ground_truth.yaml ─────────────────────────────► evaluation ◄────────┘
                                                          ▼
                                                  eval/reports/day1.md
```

`evaluate()` never sees the ground truth. Only the evaluation step reads it.

## Code layout for this spec

```
src/auditor/
  core/       detectors.py  rules.py  evaluation.py
  adapters/databricks/  metadata.py  protection.py  profiler.py  sink.py
sql/audit/    tables.sql  functions.sql
policy/       rule_article_map.yaml
eval/reports/ day1.md
README.md
```

## Commands

| Command | What it does |
|---|---|
| `uv run auditor audit` | Inventory, profiles, rules, review queue |
| `uv run auditor evaluate` | Compares the queue with the ground truth and writes the report |
| `uv run auditor day1` | `generate`, `load`, `audit`, `evaluate` |

## Interfaces

```python
class MetadataSource(Protocol):
    def list_columns(self, schemas: list[str]) -> list[ColumnInfo]: ...

class ProtectionChecker(Protocol):
    def get_protection(self, table: TableRef) -> dict[str, ColumnProtection]: ...

class Profiler(Protocol):
    def profile_table(self, table: TableRef, run_id: str) -> TableProfile: ...

class FindingSink(Protocol):
    def upsert(self, findings: list[Finding], run_id: str) -> UpsertResult: ...

def evaluate(contract, columns, protections, profiles, articles) -> list[Finding]: ...
```

`evaluate()` is a pure function: data in, findings out. Every rule can be tested without Databricks.

## Measuring

### What a profile holds (R1)
Per column: row count, null rate, distinct count, shortest and longest text length, match counts and rates per detector, and the most common character shape (`A99.9`) for columns up to 20 characters. Per Gold table: the smallest group. No values, samples, minimums or maximums.

### Errors (R2)
Databricks error messages can quote the value that caused them. `sql_runner.py` catches the error and raises its own `QueryFailed(table, error_class)` with `from None`, so the original message never reaches a log or a traceback.

### Safe queries (R3)
Table and column names can't be sent as query parameters. Each name must exist in the inventory and is then quoted with backticks, with any backtick inside doubled. All values are sent as parameters.

### Seeing real data (R4)
In the MVP the owner runs the profiler, and the mask lets the owner through. Before profiling, a check reads how many values in each masked column equal `***`. If any do, the table is recorded as "not checked".

### Where the CPF check runs
The rule exists twice: in Python (`br_numbers.py`) and as a SQL function (`audit.cpf_is_valid`).
- **Why:** the check has to run inside Databricks so that values never leave it. Python is the readable reference.
- **Alternative:** register the Python code in Unity Catalog. One version, but it would tie the core to Databricks.
- **Trade-off:** two versions can drift apart, so a test runs the same cases through both.

## Recognizing

| Detector | Rule | Flagged when |
|---|---|---|
| CPF, structured column (R5) | 11 digits or `000.000.000-00`, check digits valid with the contract's offset | At least 80% of non-null values |
| CPF, free text (R5) | The same, with no letter or digit touching it | At least 5 valid, and at least 10% of candidates |
| Phone, free text (R7) | Area code in parentheses, or a hyphen before the last 4 digits | At least 5 matches |
| Plain hash (R8) | Equals the MD5, SHA-1 or SHA-256 of a CPF in the vault | At least 80% of non-null values |
| Small group (R9) | Smallest group by the contract's quasi-identifiers | Under 10 |

- **Structured or free text:** a column is free text when its longest value is over 20 characters. A formatted CPF has 14.
- **No letter or digit touching:** otherwise a long hash could contain an 11-digit run that looks like a CPF.
- **Offset (R6):** the contract's `cpf_check_digit_offset` is 1 for the demo and 0 for real CPFs. The default is 0.
- **Phone punctuation is required,** because one in ten random 11-digit numbers has a 9 in the third position and would look like a mobile number.
- **Plain hash limit:** only digits-only CPFs are hashed. A hash of the punctuated form or with a salt would be missed.
- **Small groups:** for tables with a `count_column`, the group size is the sum of that column. SQL's `GROUP BY` already treats missing values as a group.

The spec didn't set thresholds for phones and plain hashes. They are set here, before any code.

## Rules (R10, R11)

For each contract, on Silver and Gold only, in this order. `gold.review_queue` is skipped, because it is the auditor's own output:

1. **`stale_declaration`:** a declared column is missing from a layer in its `allowed_layers`.
2. **`wrong_layer`:** a declared column exists in a layer that isn't allowed. Stop for this column.
3. **`unprotected`:** a required tag, mask or HMAC is missing. An `hmac` column that matches plain hashes counts as missing.
4. **`undeclared`:** a detector matches something not listed in `contains`, or the column isn't in the contract.
5. **`too_identifiable`:** a Gold table's smallest group is under the minimum.

Only columns in tables that were measured are judged by steps 3 to 5. A table that failed is "not checked".

**What this can't catch:** a column that is missing from the contract and matches no detector, such as P8. We could flag every column missing from the contract, but D2 and D3 would then be false alarms. The report lists these columns as "not in the contract, nothing detected", so they are visible without being counted as findings.

## Citations (R12)

Proposed mapping for `policy/rule_article_map.yaml`. **The owner reviews this.**

| Finding | Article | Why |
|---|---|---|
| `undeclared` | Art. 6, I (finalidade) | No stated purpose for this data |
| `unprotected` | Art. 46 | Security measures are required |
| `unprotected`, plain hash | Art. 46, with art. 13 §4 | The CPF can be recovered, so it isn't pseudonymized |
| `wrong_layer` | Art. 6, III (necessidade) | More data than this layer needs |
| `too_identifiable` | Art. 12 | People could be identified again with reasonable effort |
| `stale_declaration` | Art. 37 | The record of processing doesn't match reality |

- Art. 13 §4 defines pseudonymization "for the purposes of this article", which is about public health studies. We use it as a definition by analogy, and the README says so.
- Art. 37 wasn't in the original list of articles. The alternative is art. 6, X (accountability).

## Data model

| Table | Columns |
|---|---|
| `audit.runs` | run_id, git_sha, mode, status, started_at, finished_at |
| `audit.column_inventory` | run_id, table, column, type, tags, mask_name |
| `audit.profiles` | profile_id, run_id, table, column, measurements |
| `audit.table_coverage` | run_id, table, checked, error_class |
| `gold.review_queue` | **key:** contract_id, table, column, finding_type. **Evidence:** contract_ref, article_id, profile_id or inventory run_id, summary, first_seen_run, last_seen_run. **Human:** status, decided_by, decision_note |

- A Gold table finding uses its quasi-identifiers in alphabetical order as the column: `cep+data_nasc+sexo`.
- `status` starts as `pending`.
- The summary is built from a fixed sentence and numbers, never from data values.

### Saving (R13, R14)
One `MERGE` saves all findings of a run, sent as a single JSON parameter. It either all works or changes nothing.
- **New key:** insert as `pending`.
- **Existing key:** update only the evidence columns, except `first_seen_run`. The human columns aren't in the update list.
- **No deletes.** A fixed problem stays in the queue with an older `last_seen_run`. Marking it resolved is Day 2 work.

### Partial failure (R15)
Each table is profiled on its own. If one fails, the error class goes in `audit.table_coverage` and the run continues. The run then ends as `completed_with_gaps`, and the report lists the tables not checked.

## Evaluation (R17)

A finding is correct when table, column and finding type all match the ground truth.
- **Precision:** correct findings / all findings.
- **Recall:** correct findings / planted violations.

The report has the scores, a row per planted case and decoy, every miss and false alarm, the tables not checked, the undetected undeclared columns, and the synthetic-data notice. It counts only findings seen in the current run.

## Risks

- **Quota:** one query per table, not per column.
- **Owner as profiler:** the MVP has no separate profiling identity. The README lists this as a limitation.
- **Column mask and `MERGE`:** the docs warn about `MERGE` into masked tables. The review queue has no masks, so this doesn't affect us.
