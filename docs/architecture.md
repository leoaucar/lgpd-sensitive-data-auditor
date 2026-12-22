# Architecture

How the project is built, and why. For each file, class and function, see the [code guide](code-guide.md). For the exact requirements, see [`specs/`](../specs).

## The idea in one minute

A **data contract** says which personal data each column may hold, where it may be and how it must be protected. A **lakehouse** holds the real tables. Over time the two drift apart: a CPF is typed into a notes field, a mask is forgotten, an aggregate shows a group of one person.

The auditor compares the two and writes each difference to a **review queue**, where a person decides. It never changes the data it inspects.

An auditor can only be judged on data whose problems are already known. So this project also builds its own synthetic lakehouse, with eight planted problems and three decoys.

## The big picture

```mermaid
flowchart LR
  subgraph built["The demo lakehouse"]
    G["generate<br/>seed + size"] --> C["CSV files"] --> B["Cloud Storage<br/>bucket"] --> V["Databricks<br/>Volume"]
    V --> BR["Bronze<br/>as received"]
    BR --> S["Silver<br/>tokens + masks"] --> GO["Gold<br/>aggregates"]
    BR --> VA["Vault<br/>token → CPF"]
    K["Data contract<br/>YAML"]
    T["Ground truth"]
  end
  subgraph next["The audit"]
    P["Measure<br/>counts only"] --> E["Compare with<br/>the contract"] --> Q["Review queue"] --> H["Human decision"]
    Q --> SC["Score"]
  end
  subgraph agent["The AI agent"]
    PO["LGPD and<br/>policy text"] --> AG["Explain and<br/>propose a fix"] --> CH["Checks<br/>in code"]
  end
  Q --> AG
  P -.-> AG
  CH --> Q
  S -.-> P
  GO -.-> P
  K -.-> E
  T -.-> SC
```

The boxes are the specs `data_foundation`, `deterministic_audit` and `agent_enrichment`. The fourth one, `routine_inspections`, runs the last two [every week](#the-weekly-inspection).

## The layers

| Schema | What it holds | Who can read it |
|---|---|---|
| `bronze` | Rows exactly as received, all as text, tagged | Owner |
| `silver` | Typed rows. CPFs get tokens, sensitive columns get masks | Owner |
| `gold` | Aggregates, and the review queue | Owner. The restricted identity can use only the review queue |
| `vault` | Links each CPF token to its CPF | Owner |
| `audit` | The mask and detector functions, and the measurements | Owner. The restricted identity can read it, and write only the agent's own two tables |

The **restricted identity** is a Databricks service principal. The AI agent uses it, so what it can read is limited by the platform and not by a prompt.

Three different controls protect a column, and they are easy to confuse:

- **Grant:** decides who can read the table at all.
- **Mask:** decides what a reader sees in a column.
- **Tag:** a label that says what the column is. In this project it hides nothing.

## The code

```mermaid
flowchart TD
  CLI["cli.py<br/>commands"] --> DG["datagen/<br/>synthetic data"]
  CLI --> IN["ingest/<br/>moves files"]
  CLI --> AD["adapters/databricks/<br/>SQL and lakehouse"]
  CLI --> CF["config.py<br/>settings"]
  AD --> CF
  DG --> CO["core/<br/>contract, detectors, rules,<br/>history, notice, evaluation"]
  AD --> CO
  CLI --> CO
  CLI --> AT["agent/<br/>tools, checks, limits, prompt"]
  CLI --> VX["adapters/vertex/<br/>Gemini"]
  CLI --> GI["adapters/github/<br/>issues"]
  AT --> CO
  VX --> CO
  GI --> CO
  AD --> SQL["sql/<br/>one create and one load file per table"]
```

**The rule:** `core/` never imports Databricks or Google Cloud. A test reads every import and fails the build if someone breaks it. This pattern is called *ports and adapters*: `core/ports.py` says what the auditor needs, and an adapter says how one platform provides it.

**Why:** the audit rules can be tested in milliseconds with no account, and another database would need new adapters but not new rules.

**The cost:** a few more files, and one more step to follow when reading.

## What happens in `auditor load`

```mermaid
sequenceDiagram
  participant U as You
  participant C as cli.load
  participant L as Lakehouse
  participant G as Bucket
  participant D as Databricks
  U->>C: auditor load
  C->>C: check the CSV files and settings
  C->>L: set_up()
  L->>D: catalog, schemas, Volume, mask, grants, key
  C->>L: check_dataset()
  L-->>C: stop if Bronze holds another dataset
  C->>G: upload the files
  G->>D: copy them to the Volume
  C->>L: build()
  L->>D: Bronze (3 tables at once)
  L->>D: vault and Silver (4 at once)
  L->>D: Gold (2 at once)
  L-->>U: row count of every table
```

Running it again is safe. `COPY INTO` skips files it has already loaded, and the other layers replace their rows without recreating the tables.

## What happens in `auditor audit`

1. **Set up:** create the audit tables and the queue if they're missing, and update the detector functions.
2. **Inventory:** read which columns exist, with their tags and masks.
3. **Measure:** one query per table, up to four tables at once. Only counts, lengths and character shapes come back. A table that fails is recorded as "not checked".
4. **Judge:** `evaluate()` compares the measurements with the contract, on your computer. It never sees a value or the ground truth.
5. **Save:** the measurements first, then what this run found, then all findings in one `MERGE`. If the run stops earlier, the queue is unchanged.

`auditor evaluate` then reads that run back and scores it against the ground truth.

## What happens in `auditor changes`

1. **Read** every run, what it checked and found, and the queue, signed in as the restricted identity.
2. **Follow** each finding from run to run, in `core/history.py`. The result is one state: new, open, reopened, resolved or not checked.
3. **Compare** the kinds of data found now with those the person saw when deciding. A new kind marks the finding as changed since the decision.

A table that couldn't be measured says nothing about its findings, so they are "not checked" and never "resolved". Nothing is written, so a decision can't be touched.

**How it knows what the person saw:** each audit saves a copy of the status next to what it found. The first run with a new status dates the decision, and the person must have seen the run before it.

**For reviewers:** to repeat the same decision after a finding changed, set it to `pending`, wait for the next audit, and decide again. Without that step the auditor can't tell that you looked a second time.

## The weekly inspection

```mermaid
flowchart LR
  T["GitHub Actions<br/>Mondays, or by hand"] -- "restricted identity" --> J["Databricks job<br/>runs as the owner"]
  J --> DB[("audit tables<br/>and review queue")]
  T -- "10-minute Google login" --> E["explain --missing"] --> DB
  DB --> N["notify"] --> I["GitHub Issue<br/>only if needed"]
```

1. **`auditor inspect`** starts the job and waits. The job runs the same `run_audit` as `auditor audit`.
2. **`auditor explain --missing`** explains the rules' findings that have no text yet. With none, no model is called. If it fails, the inspection continues.
3. **`auditor notify`** compares the audits and opens one issue if a person is needed. After a failed audit it compares nothing, because the latest finished audit would be last week's.

**Who can do what**

| Identity | Where its login is | What it can do |
|---|---|---|
| Owner | Only on the owner's computer. The job gets it from Databricks itself | Everything |
| Restricted identity | One secret in GitHub, only for `main` | Start and cancel the job, read the measurements, write to the review queue |
| GitHub's Google login | Nowhere. GitHub proves which workflow is running and gets a login that expires in minutes | Call Gemini, nothing else |

**What a stolen restricted secret could do:** start or cancel audits, read the measurements, and change or delete rows in the review queue, decisions included. **What it couldn't do:** read any personal data, change the job or its permissions, or call Gemini. Delta's table history would allow a restore, and deleting the secret in Databricks stops it.

**What a stranger's pull request could reach:** nothing. The workflow never starts from one, the secret is only given to `main`, and Google checks the repo, the branch and the workflow file.

**To set it up for another repo:** create the GitHub environment `inspection`, limited to `main`, with the four Databricks values and `GOOGLE_LOGIN_PROVIDER`. In Google Cloud, create a Workload Identity pool and provider whose condition names the repo's numeric ID, `refs/heads/main` and the workflow file. Give it a custom role with only `aiplatform.endpoints.predict`. A new permission can take a minute or two to work.

## What happens in `auditor explain`

1. **Sign in** as the restricted identity, and read the latest audit into memory: findings, inventory and measurements.
2. **List the work:** each finding to explain, then each measured column that nobody declared.
3. **Hold one short conversation per item.** The model asks for a tool, our code runs it and sends back the answer, at most six times. The tools read only what is in memory and the policy text.
4. **Check** each suggestion: the names, the evidence, the length, personal numbers, and that every citation was looked up in this conversation. A rejected one is counted, and its text isn't kept.
5. **Save** the log, then two `MERGE` statements: one fills in the AI columns, the other adds the agent's own findings as `pending`.

The model never sees a value, never writes SQL, and isn't told which article the rules cited. `auditor compare` then scores the rules, three agent runs and a "flag everything" baseline on the same audit.

## Main decisions

| Decision | Why | What it costs |
|---|---|---|
| **Keyed tokens (HMAC)** for CPFs, not a plain hash | There are few enough CPFs to hash them all, so a plain hash can be reversed. Without the key, an HMAC can't | A leaked key makes every token reversible |
| **The key stays in a secret scope** and is used inside SQL | It never appears in query text, logs or the repo | Depends on `secret()`, a preview feature |
| **`INSERT OVERWRITE`**, never recreate a table | Tags and masks that a person added survive the next load | A schema change needs its own step |
| **Tags and masks set only at creation** | Setting them on every load would undo a person's fix | A change to the starting setup needs a `reset` |
| **`COPY INTO`** for Bronze | Plain SQL that remembers which files it loaded | It skips a changed file with the same name, so names carry the seed and size |
| **Invalid CPFs on purpose** | A generated CPF can't belong to a real person | The detector needs a setting, `cpf_check_digit_offset` |
| **Errors keep only their class** | Databricks messages can quote the value that failed | Debugging sometimes takes an extra step |
| **SQL in files**, not in Python strings | The transformations can be read and reviewed on their own | Placeholders are filled in by a small function |
| **Count in SQL, decide in Python** | Values stay in Databricks, and the rules can be tested without it | The CPF check exists twice, and a test compares both |
| **Each run saves its own list of findings** | The queue alone can't tell "still open" from "came back" | One more table. Runs from before it can't be compared |
| **Limits of 80%, 10% and 5 matches** | One random number in 100 looks like a CPF | A column with only a few CPFs is missed |
| **One `MERGE` that never deletes** | A rerun can't lose a human decision | A fixed problem stays in the queue, with an older run |
| **A hand-written agent loop**, not a framework | Every step is visible and can be tested with a scripted model | We write the limits and error handling ourselves |
| **The agent writes to the queue itself** | One place for people to look | Databricks grants the whole table, so only our code protects the human columns |
| **Keyword search (BM25)**, not embeddings | Small, free and easy to explain | It misses questions that use other words |
| **Checks in code**, not in the prompt | A prompt can be ignored, a check can't | They prove that a citation exists, not that it fits |
| **GitHub starts the job**, not a Databricks schedule | The same place starts the audit, runs the agent and tells people | GitHub stops schedules after 60 days without activity |
| **An issue only when someone is needed** | A weekly message that says "nothing" would soon be ignored | A run that never started is silent |
| **A decision is dated by the next audit** | The reviewer only changes one word | Deciding the same thing twice needs a step through `pending` |
| **Pydantic models** | Bad data is refused where it enters | One more dependency |

## Safety rules, and what enforces them

| Rule | Enforced by | Proved by |
|---|---|---|
| Runs only on the demo catalog | `SqlRunner.__init__` | `test_any_other_catalog_is_refused` |
| No real person's number in the data | `_until_harmless` | `test_no_eleven_digit_number_is_officially_valid` |
| The generator uses no outside data | Its only inputs are a seed and a size | `test_the_generator_reads_no_file_and_no_network` |
| No raw value in an error | `SqlRunner._run` | `test_an_error_keeps_only_its_class` |
| No raw value in a measurement | `ColumnProfile` has no field for one | `test_a_profile_has_no_place_for_raw_values` |
| No CPF in the results, the output or the report | Only counts are saved | V2, a search for every CPF |
| A rerun keeps human decisions | The `MERGE` leaves those columns out | `test_a_rerun_never_writes_the_human_columns` |
| The rules can't see the answers | Only `evaluation.py` reads them | `test_the_rules_never_read_the_ground_truth` |
| The restricted identity can't read personal data | Databricks grants | V17, on the real workspace |
| The agent never writes a human column | Its two `MERGE` statements leave them out | `test_v7_the_agent_changes_no_decision_and_no_evidence` |
| The agent can't change the evidence | Databricks grants | `test_v6_the_agent_cannot_change_the_evidence` |
| A column name can't give orders | Fixed tools that only read memory | `test_a_column_name_with_instructions_gains_nothing` |
| The agent can't overspend | `Budget.allow`, before each call | `test_a_call_that_does_not_fit_is_never_made` |
| A finding nobody could check is never "resolved" | `_was_checked` | `test_v3_a_table_that_cannot_be_measured_is_not_checked` |
| Whoever starts the job can't change it | Databricks permissions | `test_v13_the_restricted_identity_cannot_change_the_job` |
| A parameter can't change what the job does | `job.main` refuses any | `test_a_run_with_a_parameter_stops_before_any_audit` |
| The public issue holds no value, name of a person or AI text | `write_notice` has no place for them | `test_v22_a_decision_is_published_only_as_a_known_word` |
| No pull request can use the logins | The workflow's triggers and the GitHub environment | `test_v14_no_pull_request_can_start_the_inspection` |
| No secret in the repo | `.gitignore` and `gitleaks` | CI, on the whole history |
| Nothing reaches `main` unchecked | GitHub ruleset, with no exceptions | V22, a pull request that broke a rule |

## The planted cases

| ID | Where | What's wrong | Created in |
|---|---|---|---|
| P1 | `silver.pessoas.deficiencia` | No tag or mask | `sql/silver/pessoas.create.sql` |
| P2 | `silver.pessoas.cpf` | Raw CPF outside Bronze | `sql/silver/pessoas.load.sql` |
| P3 | `silver.atendimentos.obs` | CPF and phone in free text | `datagen/templates.py` |
| P4 | `silver.pessoas.campo_07` | CPFs under a vague name | `sql/silver/pessoas.load.sql` |
| P5 | `gold.perfil_territorial` | Groups of one person | `sql/gold/perfil_territorial.load.sql` |
| P6 | `silver.pessoas.cpf_sha256` | Plain hash, reversible | `sql/silver/pessoas.load.sql` |
| P7 | `silver.familias.telefone_contato` | Declared, but doesn't exist | `contracts/cadunico.yaml` |
| P8 | `silver.atendimentos.cod_ref` | Health codes under a vague name | `datagen/generate.py` |
| D1 | `silver.pessoas.cpf_hash` | Nothing: a keyed hash | `sql/silver/pessoas.load.sql` |
| D2 | `silver.atendimentos.protocolo` | Nothing: random 11-digit numbers | `datagen/generate.py` |
| D3 | `silver.atendimentos.cod_equipamento` | Nothing: only looks like a health code | `datagen/generate.py` |

The auditor must find the P cases and stay silent on the D cases. The rules miss P8, because no simple rule can see it. The agent reported it in one run of three.

## Known limits

- The data is small and the problems were planted by the same people who write the auditor. A good score proves the method, not real-world accuracy.
- A column missing from the contract is only reported if a detector recognizes something. The rest are listed in the report.
- A few CPFs in a column (under 5, or under 10% of the candidates) are not reported, and phones are only searched for in free text.
- The agent's text can be wrong, and its answers change between runs. In the one run that reported P8, it didn't recognize health codes.
- Someone who stole the agent's password could change or delete decisions in the queue. Delta's table history would allow a restore.
- Only plain hashes of CPFs without punctuation are recognized, and the auditor can't tell whether the HMAC key has leaked.
- The owner runs the measurements, because the mask must let them through. A separate measuring identity would be safer.
- A decision made between two audits is dated to the earlier one. If the data changed in between, the finding is marked as changed, which is the safe side.
- The legal bases in the contract are plausible examples, not legal advice.
- Area code 23 is listed as unused by a news source, not by an official list.

## How to study this

Read in this order. After each step, try to answer the question without looking.

1. **`contracts/cadunico.yaml`**: why can `obs` be sensitive and still not be allowed to hold a CPF?
2. **`core/contract.py`**: which mistakes can Pydantic catch alone, and which need `_find_problems`?
3. **`core/models.py`** and **`core/ports.py`**: what would change to support Postgres?
4. **`core/br_numbers.py`**: why can a CPF with shifted check digits never be valid?
5. **`datagen/generate.py`**: why do random protocol numbers also need checking?
6. **`sql/`**, in the order Bronze, vault, Silver, Gold: what survives a reload, and why?
7. **`adapters/databricks/sql_runner.py`**: why is the original error message thrown away?
8. **`adapters/databricks/lakehouse.py`**: what happens if tagging a new table fails halfway?
9. **`tests/integration/test_lakehouse.py`**: how do we know a refusal is about permissions and not a stopped warehouse?
10. **`core/detectors.py`**: why isn't one valid CPF enough to flag a column?
11. **`adapters/databricks/profiler.py`**: what could a column name do to a query, and what stops it?
12. **`core/rules.py`**: what is still reported about a table that couldn't be measured?
13. **`adapters/databricks/sink.py`**: what may a rerun change in the queue, and what may it never change?
14. **`agent/loop.py`** and **`agent/tools.py`**: what could a hostile column name make the agent do?
15. **`agent/checks.py`**: what does a valid citation prove, and what doesn't it prove?
16. **`core/comparison.py`**: why compare the agent with "flag everything"?
17. **`core/history.py`**: how can a finding be missing from an audit and still not be resolved?
18. **`databricks.yml`** and **`job.py`**: who runs the audit, and what can the one who starts it change?
19. **`core/notice.py`**: which free text could have leaked into a public issue?

Every `REVIEW:` point in the code, with its answer, is in [the review questions](learning/review-questions.md).
