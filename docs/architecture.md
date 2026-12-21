# Architecture

How the project is built, and why. For each file, class and function, see the [code guide](code-guide.md). For the exact requirements, see [`specs/`](../specs).

## The idea in one minute

A **data contract** says which personal data each column may hold, where it may be and how it must be protected. A **lakehouse** holds the real tables. Over time the two drift apart: a CPF is typed into a notes field, a mask is forgotten, an aggregate shows a group of one person.

The auditor compares the two and writes each difference to a **review queue**, where a person decides. It never changes the data it inspects.

An auditor can only be judged on data whose problems are already known. So this project also builds its own synthetic lakehouse, with eight planted problems and three decoys.

## The big picture

```mermaid
flowchart LR
  subgraph built["Built: data foundation"]
    G["generate<br/>seed + size"] --> C["CSV files"] --> B["Cloud Storage<br/>bucket"] --> V["Databricks<br/>Volume"]
    V --> BR["Bronze<br/>as received"]
    BR --> S["Silver<br/>tokens + masks"] --> GO["Gold<br/>aggregates"]
    BR --> VA["Vault<br/>token → CPF"]
    K["Data contract<br/>YAML"]
    T["Ground truth"]
  end
  subgraph next["Next: the audit"]
    P["Measure<br/>counts only"] --> E["Compare with<br/>the contract"] --> Q["Review queue"] --> H["Human decision"]
    Q --> SC["Score"]
  end
  S -.-> P
  GO -.-> P
  K -.-> E
  T -.-> SC
```

The left box exists today. The right box is the spec in progress, `deterministic_audit`: the measurements exist, and the rules and the review queue come next.

## The layers

| Schema | What it holds | Who can read it |
|---|---|---|
| `bronze` | Rows exactly as received, all as text, tagged | Owner |
| `silver` | Typed rows. CPFs get tokens, sensitive columns get masks | Owner |
| `gold` | Aggregates only | Owner. Later, the restricted identity can read the review queue |
| `vault` | Links each CPF token to its CPF | Owner |
| `audit` | The mask and detector functions, and the measurements | Owner and the restricted identity |

The **restricted identity** is a Databricks service principal. The Day 2 AI agent will use it, so its limits come from the platform and not from a prompt.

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
  DG --> CO["core/<br/>contract, models, interfaces, CPF rules"]
  AD -. "next spec" .-> CO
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
| **Pydantic models** | Bad data is refused where it enters | One more dependency |

## Safety rules, and what enforces them

| Rule | Enforced by | Proved by |
|---|---|---|
| Runs only on the demo catalog | `SqlRunner.__init__` | `test_any_other_catalog_is_refused` |
| No real person's number in the data | `_until_harmless` | `test_no_eleven_digit_number_is_officially_valid` |
| The generator uses no outside data | Its only inputs are a seed and a size | `test_the_generator_reads_no_file_and_no_network` |
| No raw value in an error | `SqlRunner._run` | `test_an_error_keeps_only_its_class` |
| No raw value in a measurement | `ColumnProfile` has no field for one | `test_a_profile_has_no_place_for_raw_values` |
| The restricted identity can't read personal data | Databricks grants | V17, on the real workspace |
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

The auditor must find the P cases and stay silent on the D cases. P8 is expected to be missed on Day 1, because no simple rule can see it.

## Known limits

- The data is small and the problems were planted by the same people who write the auditor. A good score proves the method, not real-world accuracy.
- The owner runs the measurements, because the mask must let them through. A separate measuring identity would be safer.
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
