# Code guide

Every file, class and function, with what it does and why it exists. For the big picture, start with [architecture.md](architecture.md).

Names that start with `_` are internal: only their own file uses them. A unit test checks that no class or function is missing from this page.

**Contents:** [Commands](#commands-srcauditorclipy) · [Settings](#settings-srcauditorconfigpy) · [Core](#core-srcauditorcore) · [Agent](#agent-srcauditoragent) · [Synthetic data](#synthetic-data-srcauditordatagen) · [Moving files](#moving-files-srcauditoringestuploadpy) · [Databricks](#databricks-srcauditoradaptersdatabricks) · [SQL](#sql-files-sql) · [Platform check](#platform-check-scriptsplatform_checkpy) · [Tests](#tests) · [Other files](#other-files)

---

## Commands: `src/auditor/cli.py`

The entry point. `uv run auditor ...` calls `main`.

| Function | What it does |
|---|---|
| `main` | Reads the command line and runs one command. `day1` is `generate`, `load`, `audit` and `evaluate`, in order. Known errors end with one clear line instead of a traceback |
| `write_dataset` | Generates the data, writes the CSV files and prints how many rows each has |
| `load` | The whole path from CSV to Gold: checks the files and settings, sets up Databricks, uploads and builds. Returns the row count of each table |
| `audit` | Runs one audit from your computer, signed in through the browser |
| `run_audit` | The audit itself: measures Silver and Gold, compares them with the contracts and fills the review queue. The weekly job calls it too |
| `deploy` | Saves the job's settings, then lets the Databricks tool create or update the job from `databricks.yml` |
| `measure` | Reads the inventory and protections of one contract's tables, then measures up to four tables at a time |
| `attempt` | Inside `measure`: measures one table, and turns a failure into its error class so the others continue |
| `Measurements` | What `measure` returns: columns, protections, profiles, and the tables that failed |
| `AuditResult` | What `audit` returns: each table's error, the findings, and how many were new |
| `read_changes`, `Changes` | Compares the latest run with the ones before it, and adds the exposure of the last two |
| `measured` | Inside `read_changes`: the exposure of one run |
| `print_changes` | Shows the states, the decisions and the exposure |
| `NothingToAudit` | The layers have no tables. Without this, every declared column would be reported as missing |
| `print_audit` | Shows which tables were checked and what was found |
| `build_report` | The report of the latest run, as text |
| `write_report` | Saves that report in `eval/reports/day1.md` and prints the score |
| `explain_with_gemini` | Signs in as the restricted identity, runs the agent one to three times and prints how each item ended |
| `explain` | One agent run over the latest audit: read, work, save. It takes any model, so the tests use a scripted one |
| `explain_missing` | The agent's weekly role: only the rules' findings with no explanation. With none, it ends before reaching a model |
| `key_of` | The queue's key of one of the agent's items |
| `notify` | The last step of the weekly run: compares, opens an issue if needed, and fails if something went wrong |
| `Explained` | How one agent run ended |
| `write_comparison` | Scores the rules and the last three agent runs, and writes `eval/reports/day2.md` |
| `git_sha` | The version of the code, saved with each run. It ends in `-dirty` if there were unsaved changes |
| `reset` | Drops the five demo schemas, but only after you type the catalog name |

`load` checks that Bronze doesn't already hold another dataset **before** uploading anything, so a mistake costs nothing.

## Settings: `src/auditor/config.py`

| Name | What it does |
|---|---|
| `ConfigError` | A missing or unsafe setting. The message names the setting, never its value |
| `Settings` | Where to connect. Frozen, and the secret is hidden when the object is printed |
| `load_settings` | Reads `.env`. Google's project and bucket are only required when asked for. Its values win over the shell, so a work login can't be used by accident |
| `required` | Inside `load_settings`: returns one setting, or stops and names it |
| `check_google_login` | Stops unless the Google login belongs to this project |
| `_is_github_login` | Accepts the short-lived login that GitHub gets, and refuses any stored key |

---

## The weekly job: `src/auditor/job.py`

`main` is what Databricks runs. It refuses any parameter, then does the same audit as `auditor audit`.

---

## Core: `src/auditor/core/`

The rules and data shapes. Nothing here knows about Databricks or Google Cloud.

### `contract.py`: the data contract

Reads a YAML contract and refuses it if anything is wrong.

| Name | What it does |
|---|---|
| `Classification` | The six sensitivity levels. The value is also the tag expected on the column |
| `ContractError` | An invalid contract. The message names the file and each wrong field |
| `ColumnRule` | One column: classification, purpose, legal basis, allowed layers, expected identifiers and protection |
| `GoldRule` | The smallest group a Gold table may show, and the column that counts people |
| `TableRule` | The columns of one table, and its Gold rule if it has one |
| `Contract` | One database: its ID, platform, layers and tables |
| `Contract._is_consistent` | Runs when a contract is created, and refuses it if `_find_problems` finds any |
| `Contract._find_problems` | Checks what one field can't know alone, such as a layer name that isn't declared |
| `_basis_fits` | Sensitive data needs a legal basis from art. 11, other personal data one from art. 7 |
| `quasi_identifiers` | The columns of a table that could identify someone together, in alphabetical order |
| `load_contract` | Reads one file, and turns YAML and Pydantic errors into a `ContractError` |
| `load_contracts` | Reads every contract in a folder. Two files can't share an ID |

**Worth knowing:** `contains` is separate from `classification`. The first says which identifiers are expected in a column, the second how sensitive it is. That is how a CPF inside an already sensitive notes field is still caught.

### `models.py`: the data that moves between steps

| Name | What it represents |
|---|---|
| `Model` | The base of all models. Unknown fields are errors, and fields can't be reassigned |
| `FindingType` | The five kinds of problem the auditor can report |
| `TableRef` | A table's address: schema and name |
| `TableRef.full_name` | The address as one text, for labels and records. SQL uses `quote_table` instead |
| `ColumnInfo` | A column that exists, with its type |
| `ColumnProtection` | The tags and mask a column really has |
| `ColumnProfile` | Measurements of one column: counts, lengths and a character shape such as `A99.9` |
| `TableProfile` | Measurements of one table in one run |
| `Finding` | One problem, with its contract entry, LGPD article and evidence |
| `Finding._has_one_kind_of_evidence` | Refuses a finding with no evidence, or with two kinds |
| `ToolSpec`, `ToolCall`, `ToolResult` | A tool offered to the agent, a call it asked for, and the answer it got |
| `LLMStep` | One reply of the model, with the tokens it used |
| `SuggestionRecord` | How one attempt of the agent ended. It has no field for a rejected text |
| `UpsertResult` | How many findings a save added and how many it refreshed |

**Worth knowing:** `ColumnProfile` has no field for a sample, a minimum or a maximum. The safest way not to leak a value is to have nowhere to put it.

### `ports.py`: what the auditor needs from outside

Six interfaces, written as `Protocol` classes. The Databricks and Gemini adapters implement them.

| Interface | Method | What it must provide |
|---|---|---|
| `MetadataSource` | `list_columns` | Every column that exists |
| `ProtectionChecker` | `get_protection` | The tags and mask of each column |
| `Profiler` | `profile_table` | Measurements, taken inside the platform |
| `FindingSink` | `upsert` | Saving findings without touching human decisions |
| `LLMClient` | `start_chat` | A language model that can call tools |
| `LLMChat` | `count_next`, `send` | One conversation, with a token count before each message |

`LLMFailed` is a failed call to the model, reduced to the kind of error.

### `detectors.py`: what counts as a CPF, a phone or a plain hash

| Name | What it does |
|---|---|
| `is_cpf` | True if a whole value is a CPF, with or without punctuation |
| `count_cpfs` | How many numbers in a text look like a CPF, and how many are valid |
| `count_phones` | How many Brazilian phone numbers a text holds |
| `is_free_text` | True if a column's longest value has more than 20 characters |
| `find_identifiers` | Decides what a column holds, from its counts alone |
| `_reaches` | Compares a count with a limit in whole numbers, so exactly 80% is never rounded down |

| Column | Flagged when |
|---|---|
| CPF, structured | At least 80% of the filled values are valid |
| CPF, free text | At least 5 are valid, and at least 10% of the candidates |
| Phone, free text | At least 5 |
| Plain hash of a CPF | At least 80% of the filled values |

**Worth knowing:** about 1 in 100 random 11-digit numbers is a valid CPF by chance. In the demo, `protocolo` has 148 of them in 15,000 rows, and it is rightly not flagged.

### `rules.py`: turns measurements into findings

| Name | What it does |
|---|---|
| `undeclared_columns` | The columns that the contract doesn't mention and that gave no finding |
| `reported_by_agent` | Builds the finding for a column that the agent reported. Only the article comes from the agent |
| `evaluate` | Compares one run with the contract and returns the findings. It reads no file and no database |
| `_stale_declarations` | Declared, but the column doesn't exist |
| `_wrong_layer` | Found in a layer the contract doesn't allow. Nothing else is reported for that column |
| `_unprotected` | A required tag, mask or keyed hash is missing or doesn't work |
| `_undeclared` | An identifier was detected that the contract doesn't mention |
| `_too_identifiable` | A Gold table's smallest group is under the minimum |
| `Citation`, `Citation.article_id` | The LGPD articles of one kind of finding, and those articles as one text |
| `ArticleMap` | One citation per kind of finding. A missing one is an error |
| `load_articles` | Reads `policy/rule_article_map.yaml` |
| `_Place`, `_Place.finding` | Where a finding is, and the one place where findings are built |
| `_rule_of` | What the contract says about a column |
| `_contract_ref` | The closest contract entry that exists: the column, its table, or the layer |
| `_column_profile` | One column's measurements, if its table was measured |
| `_share` | Describes a count, such as `310 of 1090` |

**Worth knowing:** a table that couldn't be measured is still checked for missing columns and wrong layers, because the inventory is enough for those. Nothing else is claimed about it.

### `evaluation.py`: scores a run

The only module that reads the ground truth.

| Name | What it does |
|---|---|
| `Case`, `GroundTruth` | One planted problem or decoy, and the whole list |
| `load_ground_truth` | Reads `eval/ground_truth.yaml` |
| `RunRecord` | What the audit tables say about one run |
| `Score` | The cases found, the cases missed and the false alarms |
| `Score.precision`, `Score.recall` | Correct findings out of all findings, and out of all planted problems |
| `score` | Matches findings with cases. Table, column and type must all agree |
| `silent_columns` | Columns that nobody declared and that gave no finding. P8 is among them |
| `render_report` | Writes the report as Markdown |
| `_case_row` | One line of its table |
| `table_of` | The table a case is about |
| `short` | A table's name without the catalog |
| `bullets` | A list, or "None." |
| `ratio` | A share, with its counts next to the percentage |

### `history.py`: what changed since the runs before

| Name | What it does |
|---|---|
| `compare` | Gives each rule finding its state after the latest run, next to the person's decision |
| `recorded_runs` | The finished runs, in order, from the first one that saved its findings. Refuses a run that stopped halfway |
| `_saved_its_findings` | Tells a run that found nothing from an old one that didn't save what it found |
| `_follow` | Walks through the runs and returns the final state, and the date it counts from |
| `_was_checked` | Whether a missing finding is really gone |
| `_changed_since_decision` | Whether there is a kind of data that the person couldn't have seen |
| `waiting_from_agent` | The agent's findings that nobody decided on |
| `exposure` | Counts one run's findings, undeclared columns and checked tables |
| `State` | The five states |
| `FindingKey` | What makes two findings the same problem |
| `SeenFinding`, `PastRun` | A finding as one run saw it, and one run |
| `QueueEntry` | A row of the review queue, as it is now |
| `Change`, `Exposure` | The answers: one finding's state, and one run's totals |
| `Changes` | Everything that `auditor changes` and the issue show |

**Worth knowing:** a run is compared with the last one that *checked the table*, not simply the last one. Otherwise, one week without access would make every finding look new again.

### `notice.py`: the public message about an inspection

| Name | What it does |
|---|---|
| `write_notice` | Writes the issue, or returns nothing if nobody needs to act |
| `needs_attention` | Whether one finding is worth an issue: new, changed, or back without having been rejected |
| `failures_in` | What went wrong, from how each step ended |
| `Failure` | The four things that can go wrong, each with a fixed text |
| `Notice` | A title, a body and a hidden marker |
| `decision` | A person's decision in one known word. Anything else is only "decided" |
| `safe_name` | Makes a name safe to publish: no Markdown, mention, CPF or phone |
| `_table`, `_place`, `_exposure` | The parts of the body |

**Worth knowing:** `status` is free text, so someone could type a name in it. That is why the issue only shows words it knows.

### `comparison.py`: the rules next to the agent

| Name | What it does |
|---|---|
| `AgentRun`, `AgentRun.ended` | What one complete run did, and its items with a given outcome |
| `latest_runs` | The last three runs, if they used the same model and instructions |
| `NotComparable` | There are too few runs, or they differ |
| `with_agent` | Scores the rules plus what the agent added |
| `flag_everything` | A pretend agent that reports every undeclared column. The real one must do better |
| `citation_quality` | How many accepted texts cite an article that the rules' map expects |
| `render_comparison` | Writes the report as Markdown |
| `_row`, `_case_row`, `_rejections`, `_cost` | Small parts of the report |

### `br_numbers.py`: CPF and NIS rules

Both numbers end in check digits computed from the others, so a typo can be noticed.

| Function | What it does |
|---|---|
| `_check_digit` | The shared arithmetic: multiply each digit by its weight, add up, reduce to one digit |
| `cpf_check_digits` | The two check digits for 9 digits. `offset=1` shifts them, which makes a demo CPF |
| `nis_check_digit` | The same for the NIS, which has one check digit |
| `is_valid_cpf` | Checks 11 digits. Offset 0 is the official rule. One repeated digit is never valid |
| `is_valid_nis` | The same for a NIS |
| `is_officially_valid` | True if the number could be a real CPF **or** a real NIS |

**Worth knowing:** nine digits have exactly one valid pair of check digits. Adding 1 to each always gives another pair, so a demo CPF can't be valid.

---

## Agent: `src/auditor/agent/`

Being built, in the spec `agent_enrichment`. No command uses it yet.

### `prompts.py`: what the agent is told

| Name | What it does |
|---|---|
| `question` | Describes one item, with its names inside JSON. It leaves out the article that the rules cited |
| `prompt_hash` | Identifies the exact wording a run used, so only runs with the same wording are compared |

### `loop.py`: one run and its conversations

| Name | What it does |
|---|---|
| `list_items` | The findings to explain, then the measured columns that nobody declared |
| `work_through` | One conversation per item. A failed one doesn't stop the others, and at a limit the rest is listed as failed |
| `Worked`, `Worked.records` | How one item ended, with each rejection |
| `converse` | Asks the model, runs the tools it wants and sends the answers back, until something is accepted, it stops asking or a limit is reached |

### `tools.py`: everything the agent can do

| Name | What it does |
|---|---|
| `TableArgs`, `ColumnArgs`, `SearchArgs` | The arguments each reading tool accepts. The model sees them as a JSON schema |
| `Toolbox` | The tools of one conversation, with what was accepted and rejected in it |
| `Toolbox.run` | Runs one call. A wrong one gets an error as its answer, and does nothing |
| `Toolbox._list_columns`, `Toolbox._describe` | A table's columns, with their tags and masks |
| `Toolbox._get_profile` | One column's measurements, with their ID |
| `Toolbox._search_policy` | Searches the policy and remembers the results, because only those can be cited |
| `Toolbox._submit` | Checks a suggestion, and keeps it or says why not |

**Worth knowing:** the tools only read what the audit recorded, already in memory. Nothing the model writes ever becomes part of a query.

### `checks.py`: what may be saved

| Name | What it does |
|---|---|
| `Item` | One finding to explain, or one undeclared column to look at |
| `Snapshot` | What one audit recorded |
| `Snapshot.has_column` | Whether the audit saw a column |
| `Snapshot.evidence_id` | The measurement behind an item, or the audit run if it has none |
| `Suggestion` | What the agent wants to save, with a limit on every text |
| `Reason` | Why a suggestion was rejected |
| `check` | Returns the suggestion, or the first reason to reject it |

### `budget.py`: when it must stop

| Name | What it does |
|---|---|
| `Budget` | What one run has used so far |
| `Budget.allow` | Refuses a call that doesn't fit, before it is made |
| `Budget.charge` | Records what a call used |
| `LimitReached` | The next call doesn't fit |
| `ask` | Counts, checks, sends and records. A failed call is charged at its maximum |

### `policy.py`: the policy it can cite, and the search

| Name | What it does |
|---|---|
| `Provision` | One article, item or paragraph, with its ID, its source, its kind (law, guidance, decision or internal) and the opening text it depends on |
| `load_policy` | Reads the four policy files, and refuses an ID used twice |
| `words` | Splits a text into plain words: no accents, capitals, plurals or common words |
| `_singular` | Turns the usual Portuguese plurals into the singular |
| `PolicySearch` | Counts the words of every provision once, then answers questions |
| `PolicySearch.search` | The three best provisions, or none if no word matches |
| `PolicySearch._score` | BM25: rare words count more, repeated words help less, long texts get no advantage |

**Worth knowing:** only the same word matches. A question about "salário" won't find a text about "renda".

---

## Synthetic data: `src/auditor/datagen/`

### `generate.py`: builds the three datasets

The only inputs are a seed and a number of people. The same inputs always give the same bytes.

| Function | What it does |
|---|---|
| `generate` | Returns people, families and visits as rows |
| `file_name` | Names a file after its seed and size, because loading skips a name it has already seen |
| `write_csv` | Writes one CSV per dataset, with the same bytes on every operating system |
| `_familias` | Families with an income. Money is counted in cents, to avoid rounding differences |
| `_pessoas` | People. Each family gets one person first, then the rest are spread at random |
| `_atendimentos` | Visits, with a note, a health code, a unit code and a protocol number |
| `_note` | Chooses a sentence. About 3% hold a CPF, a phone or both, and about 5% a harmless number |
| `_date` | A random day in a period, by counting days, so timezones can't change it |
| `_unique` | Draws again until the number is new |
| `_until_harmless` | Draws again until the number is neither a valid CPF nor a valid NIS |
| `_digits` | A string of random digits |
| `_cpf` | A demo CPF, with shifted check digits |
| `_nis` | A demo NIS, with a shifted check digit |
| `draw` | Inside `_cpf` and `_nis`: makes one candidate for `_until_harmless` to judge |
| `_harmless_number` | A random 11-digit number that can't be anyone's CPF or NIS |
| `_phone` | A phone in area code 23, which is listed as never assigned |
| `_cep` | A postal code below the first assigned range |

### `templates.py`: the sentences for the notes

Five lists of sentences written for this project: `PLAIN`, `WITH_CPF`, `WITH_PHONE`, `WITH_BOTH` and `WITH_PROTOCOL`. The last one gives the CPF detector something harmless to confuse.

---

## Moving files: `src/auditor/ingest/upload.py`

The one module in the package, outside the adapters, that may import platform code. Moving files between platforms is all it does.

| Function | What it does |
|---|---|
| `through_bucket` | Uploads to the bucket, then copies from the bucket to the Databricks Volume |
| `from_local` | Uploads straight to the Volume, so the project works without Google Cloud |
| `_to_volume` | Writes one file to the Volume |

**Worth knowing:** Databricks Free Edition can't be connected to the bucket directly, so the bytes pass through your computer.

## Databricks: `src/auditor/adapters/databricks/`

### `sql_runner.py`: runs SQL safely

| Name | What it does |
|---|---|
| `QueryFailed` | A failed statement, reduced to a label and an error class |
| `owner_client` | Signs in as the owner, through the browser |
| `restricted_client` | Signs in as the restricted identity, with its own secret |
| `SqlRunner` | Runs statements in the demo catalog. Refuses to be created for any other |
| `SqlRunner.run` | Runs a statement and returns its rows as text |
| `SqlRunner.create_catalog` | The only statement that runs outside the catalog, because it creates it |
| `SqlRunner.scalar` | Runs a statement that returns one value |
| `SqlRunner.count` | Runs a statement that returns one number |
| `SqlRunner._run` | Turns every error into a `QueryFailed` and drops the original message |
| `SqlRunner._execute` | Sends the statement and waits for it, for up to 5 minutes |

**Worth knowing:** a Databricks error can say *"cannot convert '123.456...' to a number"*. That would put a personal value in a log. Only the class, such as `CAST_INVALID_INPUT`, is kept.

### `lakehouse.py`: builds and removes the tables

| Name | What it does |
|---|---|
| `WrongDataset` | Bronze already holds another dataset, and loading would mix the two |
| `read_statements` | Reads a SQL file, fills in its `{{placeholders}}` and splits it into statements |
| `Lakehouse` | The five schemas of the demo catalog |
| `Lakehouse.set_up` | Creates the catalog, schemas, Volume, mask, grants and key, where missing |
| `Lakehouse._extend_queue` | Adds the columns that an older queue lacks. Its rows and decisions stay |
| `Lakehouse.set_up_audit` | Creates the `audit` tables and the review queue where missing, and updates the detector functions |
| `Lakehouse.check_dataset` | Raises `WrongDataset` if Bronze holds other files |
| `Lakehouse.build` | Loads Bronze, then the vault and Silver, then Gold. Independent tables run at the same time |
| `Lakehouse.drop` | Drops the five schemas. The catalog and the key stay |
| `Lakehouse._build_table` | Creates the table if it's missing, then loads it and counts its rows |
| `Lakehouse._run_file` | Runs every statement of a SQL file |
| `Lakehouse._exists` | Asks the catalog whether a table exists |
| `Lakehouse._ensure_key` | Creates the HMAC key on first use, and never replaces it |

**Worth knowing:** if tagging a new table fails, `_build_table` drops that still-empty table. Otherwise the next load would find it, assume it was finished and leave it unprotected.

### `job.py`: starts the weekly audit

| Name | What it does |
|---|---|
| `run_audit_job` | Finds the job by its name, starts it without parameters and waits. Too slow, it is cancelled |
| `_is_over` | Whether a run ended, well or not |
| `JobFailed` | The job didn't start or didn't end well. It holds only the kind of error |
| `save_job_settings` | Keeps the warehouse ID and the restricted identity's ID in the owner's secret scope |
| `connect_inside_job` | Inside Databricks: signs in as the owner of the job and reads those two IDs with `read` |

### `agent_store.py`: what the agent reads and saves

| Name | What it does |
|---|---|
| `read_unexplained` | The rules' findings of one audit that have no explanation yet |
| `read_snapshot` | Reads one audit's inventory and measurements into memory |
| `AgentStore` | The record of one agent run |
| `AgentStore.start`, `AgentStore.finish` | Record how a run began and ended, with the tokens it used |
| `AgentStore.save` | Saves the log, the explanations and the agent's own findings |
| `read_agent_runs` | Reads the complete runs over one audit, for the comparison |
| `_rows` | Lets a statement read its rows from a parameter, so they are never SQL |
| `_log_row`, `_record` | Turn a record into a row of the log, and back |

**Worth knowing:** `MERGE_EXPLANATIONS` and `MERGE_FINDINGS` are the only statements that change the queue for the agent. Neither writes a human column.

### `metadata.py`: which columns exist

| Name | What it does |
|---|---|
| `UnknownName` | A table or column that isn't in the inventory, so no query may use it |
| `quote` | Quotes one name for SQL, doubling any backtick inside it |
| `quote_table` | Quotes each part of a table's address |
| `schema_in_catalog` | Refuses a schema of any other catalog |
| `DatabricksMetadata` | Reads Unity Catalog |
| `DatabricksMetadata.list_columns` | Every column of every table and view in some schemas |

### `protection.py`: which tags and masks are applied

| Name | What it does |
|---|---|
| `DatabricksProtection` | Reads the protections from Unity Catalog, whatever the contract says |
| `DatabricksProtection.get_protection` | The tags and mask of each column of a table. An unprotected column is listed too |

### `profiler.py`: measures the tables

| Name | What it does |
|---|---|
| `DatabricksProfiler` | Measures the tables of the inventory, and refuses any other |
| `DatabricksProfiler.profile_table` | Checks the masks, measures every column, and finds the smallest group |
| `DatabricksProfiler._known` | Quotes a column name, but only if the inventory has it |
| `DatabricksProfiler._check_not_masked` | Stops if the login sees `***`, because the mask would hide problems from the auditor |
| `DatabricksProfiler._profile_sql` | Builds the one query that measures all columns |
| `DatabricksProfiler._smallest_group` | The fewest people in one group of a Gold table. A missing value is a group of its own |
| `_number` | Reads a number that may be missing |
| `_column_profile` | Turns one row of the query into a `ColumnProfile` |

**Worth knowing:** the query first turns the table into one long list of values with `stack`. Each measurement is then written once and the table is read once, however many columns it has.

### `history.py`: reads the past runs

| Name | What it does |
|---|---|
| `read_history` | Reads every run and the queue, with four queries at once. It only reads |
| `to_key` | Turns the four key columns into a `FindingKey` |

### `sink.py`: saves the results, and reads them back

| Name | What it does |
|---|---|
| `AuditLog` | The record of one run |
| `AuditLog.start` | Saves the run as `running`. If it stops halfway, it stays that way |
| `AuditLog.save_inventory` | Every column, with its tags and mask |
| `AuditLog.save_profiles` | For each table, one row for the whole table and one per column |
| `AuditLog.save_findings` | What this run found, with the status that each finding has in the queue at that moment |
| `read_columns` | Every column that existed in one run |
| `AuditLog.save_coverage` | Which tables were measured, and the kind of error of each one that wasn't |
| `AuditLog.finish` | How the run ended: `completed`, or `completed_with_gaps` |
| `AuditLog._insert` | Adds rows to an audit table, sent as one parameter |
| `ReviewQueue` | The findings waiting for a person |
| `ReviewQueue.upsert` | Saves all findings of a run in one `MERGE`: new ones as `pending`, known ones with fresh evidence |
| `NoFinishedRun` | There is no complete run to score |
| `read_latest_run` | Reads the latest run for the evaluation, and refuses one that stopped halfway |
| `_finding` | Turns a row of the queue back into a `Finding` |
| `to_table_ref` | Splits a full name into schema and table |

**Worth knowing:** the `MERGE` never deletes. A fixed problem stays in the queue with an older `last_seen_run`.

---

## Gemini: `src/auditor/adapters/vertex/llm.py`

| Name | What it does |
|---|---|
| `VertexClient`, `VertexClient.start_chat` | Connects to Gemini with the SDK's own retries switched off, and begins a conversation |
| `VertexChat` | One conversation, kept exactly as Gemini sent it, because it checks its own signatures |
| `VertexChat.count_next` | At least how many tokens the next call takes in |
| `VertexChat.send` | Sends a message. Automatic function calling is off, so our code decides what runs |
| `VertexChat._content` | Turns a question or the tools' answers into Gemini's format |
| `_failed` | Reduces any error to its kind |

---

## GitHub: `src/auditor/adapters/github/issues.py`

| Name | What it does |
|---|---|
| `GitHubIssues` | The issues of one repo, with the temporary token of a workflow |
| `GitHubIssues.open_once` | Opens an issue, unless one for the same run exists, open or closed |
| `GitHubIssues._call` | One request. An error keeps only its HTTP status |
| `GitHubFailed` | A failed call |

## SQL files: `sql/`

Each data table has two files. `*.create.sql` runs once, when the table doesn't exist, and sets its tags and masks. `*.load.sql` runs on every load and only replaces or adds rows.

| File | What it does |
|---|---|
| `setup/setup.sql` | Schemas, the landing Volume, the mask function and the grants. Safe to run again |
| `bronze/*` | Three tables, all as text. `COPY INTO` loads each file once |
| `vault/cpf_tokens` | One row per CPF, with its token |
| `silver/pessoas` | Types, tokens and masks. Also creates planted cases P1, P2, P4 and P6 |
| `silver/familias` | Income as a number. `telefone_contato` is missing on purpose (P7) |
| `silver/atendimentos` | Visits, with the notes masked |
| `gold/resumo_faixa_etaria` | People per age band and sex. `HAVING` leaves out groups under 10 |
| `gold/perfil_territorial` | People per birth date, CEP and sex. Its groups are tiny on purpose (P5) |
| `audit/tables.sql` | The runs, the inventory, the measurements, the coverage, what each run found, and `gold.review_queue`, which the restricted identity can read and write |
| `audit/agent.sql` | The agent's runs and log, and what its identity may write |
| `audit/functions.sql` | The detectors as SQL, so values never leave Databricks. The patterns come from `detectors.py` |

---

## Platform check: `scripts/platform_check.py`

A standalone script that tested each uncertain platform feature before anything was built on it. The package never imports it, and it lists its own dependencies at the top.

| Name | What it does |
|---|---|
| `main` | Runs every check, cleans up and prints the results |
| `attempt` | Runs one check and turns any error into a recorded failure |
| `clean_up` | Removes the temporary schema and secret scope, and says so if that fails |
| `check_catalog` | Creates the demo catalog from SQL |
| `check_hmac` | Compares Databricks' `hmac()` with Python's |
| `check_secret` | Uses a key from a secret scope inside SQL |
| `check_mask` | The owner sees the value, and a mask for nobody shows `***` |
| `check_insert_overwrite` | `INSERT OVERWRITE` keeps a column's tag and mask |
| `state` | Inside `check_insert_overwrite`: reads the tag and the rows, before and after |
| `check_sql_function` | A custom SQL function can loop over digits |
| `check_restricted` | The restricted identity is refused, then sees `***` with a temporary grant |
| `check_gemini` | Gemini asks for a tool and uses its answer |
| `load_settings`, `owner_client`, `restricted_client` | Settings and logins, like the ones in the package |
| `run_sql`, `scalar` | Run a statement and return its rows, or its one value |
| `error_class` | Describes an error without its message |
| `CheckFailed`, `QueryFailed` | A wrong answer, and a failed statement |
| `Result` | One line of the final table |

---

## The package: `scripts/build_hook.py`

The job has no repo, so the wheel carries the contracts, the policy, the SQL and the commit. `CommitHook` runs when a wheel is built: `CommitHook.initialize` adds the commit as a `VERSION` file.

---

## Tests

`uv run pytest tests/unit` needs no network and no login. `uv run pytest tests/integration` needs Databricks and runs only on the owner's machine.

| File | What it proves |
|---|---|
| `unit/test_contract.py` | Good contracts load, and broken ones name the file and field |
| `unit/test_models.py` | Profiles refuse raw values, and findings need evidence |
| `unit/test_import_rule.py` | Only the adapters import platform code |
| `unit/test_br_numbers.py` | The CPF and NIS rules, checked against the official wording |
| `unit/test_synthetic_data.py` | The data is repeatable, labelled and can't belong to anyone |
| `unit/test_ground_truth.py` | The list of right answers is complete and agrees with the contract |
| `unit/test_databricks_adapter.py` | Other catalogs are refused, and errors leak nothing |
| `unit/test_detectors.py` | What is and isn't a CPF or a phone, and each limit just below and exactly on it |
| `unit/test_rules.py` | Each finding type has a case that triggers it and one that doesn't, and every finding cites its sources |
| `unit/test_finding_states.py` | The state of a finding over several weeks, including unchecked and unfinished ones, and what changed since a decision |
| `unit/test_evaluation.py` | The score of a made-up set, the report, and that a rerun can't write the human columns |
| `unit/test_profiler.py` | Unknown and hostile names do nothing, errors leak nothing, and one failure doesn't stop the rest |
| `unit/test_policy.py` | Every cited article has its text, and thirteen questions find the right provision |
| `unit/test_agent.py` | The tools, each reason to reject, a hostile column name, and every limit |
| `unit/test_agent_run.py` | A whole run with a fake model, the prompt, what may be saved, and the comparison |
| `unit/test_inspection.py` | The weekly run: when an issue opens, what it may say, that it opens once, and how a failure is told |
| `unit/test_deployment.py` | The wheel has every file, the job installs the locked versions and refuses parameters, and the workflow can't start from a pull request |
| `unit/test_vertex_adapter.py` | No hidden calls to Gemini, no message in an error, and replies sent back unchanged |
| `unit/test_docs.py` | This page covers every class and function, and the links work |
| `integration/test_lakehouse.py` | Loads, tags, masks, tokens, grants and planted cases, on the real workspace |
| `integration/test_measuring.py` | A real audit: no CPF left behind, SQL agrees with Python, and a broken table is "not checked" |
| `integration/test_agent_queue.py` | A fake agent as the restricted identity: decisions and evidence survive, and no CPF is saved or sent |
| `integration/test_job.py` | The real weekly job: who started it, who it ran as, and what the restricted identity can't do. It makes no audit |
| `integration/test_history.py` | Three audits in a row, with one problem fixed, one planted and one table that fails. It restores the demo |
| `integration/test_review_queue.py` | Two audits in a row: no duplicates, a decision survives, and every finding can be traced |

`detector_cases.py` holds the detector cases that the unit and the integration tests share. `scripted_llm.py` is a fake model that follows a script, with a small invented library database. `integration/conftest.py` holds the logins, and `restored`, which puts the queue and the runs back after a test that audits.

## Other files

| File | What it's for |
|---|---|
| `contracts/cadunico.yaml` | The demo's data contract. Illustrative, not legal advice |
| `policy/rule_article_map.yaml` | Which LGPD article each kind of finding cites. Illustrative, not legal advice |
| `policy/lgpd.yaml` | The LGPD provisions the agent can cite, copied from the official text |
| `policy/anpd_guide.yaml`, `policy/anpd_decisions.yaml` | Excerpts from ANPD's guide for the public sector, and from one sanction case |
| `policy/internal_policy.yaml` | An invented internal policy for the demo |
| `eval/policy_questions.yaml` | Questions that test the policy search, written before the text or code they test |
| `eval/ground_truth.yaml` | The right answers. Only the evaluation may read it |
| `eval/reports/day1.md` | The latest score, written by `auditor evaluate` |
| `eval/reports/day2.md` | The rules next to three agent runs, written by `auditor compare` |
| `README.md`, `README.en.md`, `README.pt.md` | A short landing page, and the full text in two languages |
| `docs/learning/` | What was learned each day, with interview questions, and every review point of the code with its answer |
| `specs/` | What was asked, how it was planned and the result of every check |
| `DATA_NOTICE.md` | Why the data can't be real |
| `AGENTS.md` | Rules for AI coding agents working on this repo |
| `.github/workflows/ci.yml` | The four checks that run on every pull request |
| `.github/workflows/inspection.yml` | The weekly inspection, on Mondays or by hand |
| `databricks.yml` | The weekly job: what runs, with which packages, and who may start it |
| `deploy/job-requirements.txt` | The exact package versions for that job, taken from `uv.lock` |
| `pyproject.toml`, `uv.lock` | Settings of the tools, and the exact version of every package |
