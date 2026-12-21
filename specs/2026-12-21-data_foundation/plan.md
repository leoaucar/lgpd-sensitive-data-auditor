# Plan: Data foundation

How we build what `spec.md` asks for. Requirement numbers (R1, R2...) refer to that file.

## Flow

```
generate (seed, size) ─► data/synthetic_*.csv ─► GCS bucket ─► UC Volume
                                                                  │ COPY INTO
                                                                  ▼
                          vault.cpf_tokens ◄── bronze.* ─► silver.* ─► gold.*
```

One catalog, `lgpd_demo_synthetic`, with five schemas: `bronze`, `silver`, `gold`, `vault` and `audit`.

## Code layout for this spec

```
src/auditor/
  core/       models.py  contract.py  ports.py  br_numbers.py
  adapters/databricks/  sql_runner.py  lakehouse.py
  datagen/    generate.py  templates.py
  ingest/     upload.py
  config.py   cli.py
sql/          setup/  bronze/  vault/  silver/  gold/
contracts/    cadunico.yaml
eval/         ground_truth.yaml
scripts/      platform_check.py
tests/        unit/  integration/  fixtures/contracts/
docs/         architecture.md  code-guide.md  assets/
.github/workflows/ci.yml
DATA_NOTICE.md  README.md
```

`br_numbers.py` holds the CPF and NIS check-digit rules. The generator and, in the next spec, the detector both use it.

## Commands

| Command | What it does |
|---|---|
| `uv run auditor generate --seed 42 --people 10000` | Writes the CSV files to `data/` |
| `uv run auditor load` | Bucket, Volume, Bronze, vault, Silver, Gold |
| `uv run auditor load --source local` | The same, but skips the bucket |
| `uv run auditor reset` | Drops the demo schemas, after you type the catalog name |

`--source local` keeps the project runnable if the Google Cloud billing account is closed.

## Design choices

### Platform check (R1)
`scripts/platform_check.py` runs small, separate tests and prints pass or fail with the error class. Results go in `validation.md`.

| Check | Needed by | Fallback |
|---|---|---|
| Create a catalog from SQL | T3 | Prefixed schemas in the default `workspace` catalog |
| Service principal with OAuth secret | T3 | A second workspace user with limited access |
| Secret scope, read with `secret()` in SQL | T3 | Pass the key as a query parameter from the local environment |
| Built-in `hmac()` | T3 | A Python function in Unity Catalog |
| Column mask using `session_user()` | T3 | A group check with `is_account_group_member()` |
| `INSERT OVERWRITE` keeps tags and masks | T3 | `DELETE` then `INSERT` |
| Custom SQL function | T4 | Put the expression directly in each query |
| Gemini function calling | Day 2 | `gemini-3.8-flash` |

The Gemini check doesn't block Day 1.

### Signing in (R10)
- **Owner:** browser login through `databricks-sdk`, so there is no token to manage and no CLI to install. The SDK caches the login in the user's home folder, outside the repo. Alternative: a personal access token. Trade-off: a login window opens now and then.
- **Restricted identity:** its OAuth secret goes in `.env`, which only the owner writes.
- **Google Cloud:** the login for this project lives in its own folder, named by `CLOUDSDK_CONFIG` in `.env`, so it never touches the owner's other Google credentials. `config.py` loads `.env` before any Google library starts, and stops if the login's project isn't `GOOGLE_CLOUD_PROJECT`.
- **Settings in `.env`:** `DATABRICKS_HOST`, `DATABRICKS_WAREHOUSE_ID`, `GOOGLE_CLOUD_PROJECT`, `GCS_BUCKET`, `CLOUDSDK_CONFIG`. T0 adds the restricted identity's credentials.
- **Catalog guard:** `sql_runner.py` refuses to start unless the catalog is exactly `lgpd_demo_synthetic` (or the fallback chosen in T0). This is how "never run against anything else" is enforced.

### Numbers that can't be real (R3)
- **CPF:** draw 9 digits, compute the two correct check digits, then add 1 to each (9 becomes 0). The official check always fails.
- **NIS:** the same, with its single check digit.
- **Every other 11-digit number too.** A random one, such as `protocolo`, has about a 1% chance of being a valid CPF that belongs to someone. One function, `is_officially_valid()`, tests each generated 11-digit number against both the CPF and NIS rules, and the generator redraws until both fail.
- **Decoys stay fair.** Some `protocolo` values still pass the demo's shifted check by chance, exactly as real random numbers would pass the real one.
- **Phones** use area code 23, listed as never assigned. **CEPs** use `00xxx-xxx`, below the first assigned range (01000-000).
- **Free text** comes from sentences in `templates.py`. No names, emails or addresses.

### Repeatable output (R2)
One `random.Random(seed)` is passed to every function. Nothing uses the clock: ages are computed from a fixed reference date. Files use UTF-8 and `\n` line endings on every system, so hashes match between Windows and CI.

### Bronze (R7)
`COPY INTO` skips files it has already loaded, even if their content changed. The file name therefore includes seed and size: `synthetic_pessoas_s42_n10000.csv`. Loading a second size would mix both datasets, so `load` stops and asks for `reset` if Bronze already holds another one.

- **Alternative:** a dataset ID column filtered in Silver. More flexible, but every query must remember the filter.

### Vault and tokens (R8)
- `cpf_hash = lower(hex(hmac(key, cpf)))`, where `cpf` is digits only. It is both the join token and decoy D1.
- `vault.cpf_tokens` links `cpf_hash` to `cpf`.
- `load` creates the key on first use with Python's `secrets` module and stores it in the secret scope. It is never printed, and an existing key is never replaced, because that would change every token.

### Silver (R8)
- Tables are created once with `CREATE TABLE IF NOT EXISTS`. Tags and masks are applied only when the table is created. Data is replaced with `INSERT OVERWRITE`.
- **Why it matters:** if every load re-applied our starting tags, it would also undo fixes made by a person.
- **Mask:** `audit.mask_text(value)` returns the value to the owner and `***` to everyone else. The owner's login is filled in at setup, never written in the repo.
- NIS stays in Bronze only.

### Gold (R9)
- `gold.resumo_faixa_etaria`: people per age band and sex. Groups under 10 are left out with `HAVING`. This is the compliant table.
- `gold.perfil_territorial`: people per birth date, CEP and sex. This is planted case P5.

Both have a `qtd_pessoas` column, which the next spec uses to measure group sizes.

### Grants (R10)

| Schema | Owner | Restricted identity |
|---|---|---|
| `bronze`, `silver`, `vault` | all | nothing |
| `gold` | all | nothing, except `review_queue` when it exists |
| `audit` | all | read |

The restricted identity can't read all of Gold, because `perfil_territorial` identifies people on purpose.

## Data model

### Tables

| Table | Columns |
|---|---|
| `bronze.pessoas` | id_pessoa, id_familia, cpf, nis, data_nasc, sexo, raca_cor, deficiencia, cep |
| `bronze.familias` | id_familia, renda_per_capita |
| `bronze.atendimentos` | id_atendimento, id_pessoa, data_atendimento, obs, cod_ref, cod_equipamento, protocolo |
| `silver.pessoas` | as Bronze without `nis`, plus `cpf_hash`, `cpf_sha256` (P6), `campo_07` (P4). `cpf` is kept on purpose (P2) |
| `silver.familias` | as Bronze. `telefone_contato` is only in the contract (P7) |
| `silver.atendimentos` | as Bronze |
| `vault.cpf_tokens` | cpf_hash, cpf |

Every table also has `is_synthetic`. Bronze adds `_source_file`.

Sizes at full scale: about 10,000 people, 4,000 families and 15,000 visits. About 3% of the notes contain a CPF, a phone or both, and about 5% contain a harmless 11-digit protocol number, so the detector has something to confuse.

### Contract

```yaml
contract_id: cadunico_demo
version: 1.0.0                  # only a label until Phase 2
owner: data-steward
platform: databricks
cpf_check_digit_offset: 1       # 0, the default, for real CPFs
layers:
  bronze: lgpd_demo_synthetic.bronze
  silver: lgpd_demo_synthetic.silver
  gold: lgpd_demo_synthetic.gold
tables:
  pessoas:
    columns:
      cpf:
        classification: pessoal_identificador
        contains: [cpf]
        purpose: Identificar a pessoa no cadastro (ilustrativo)
        legal_basis: LGPD-art7-III
        allowed_layers: [bronze]
      raca_cor:
        classification: sensivel
        purpose: Monitorar equidade no atendimento (ilustrativo)
        legal_basis: LGPD-art11-II-b
        allowed_layers: [bronze, silver]
        protection:
          silver: [tag, mask]
  perfil_territorial:
    gold_rule: {min_group_size: 10, count_column: qtd_pessoas}
    columns:
      cep:
        classification: quasi_identificador
        # ...
```

- `contains` says which identifiers a column is *expected* to hold: `cpf`, `cpf_hash` or `phone`. A detector match that isn't listed is a finding.
- `protection` accepts `tag`, `mask` and `hmac`. The tag is `lgpd_class`, and its value must equal the classification.
- `cpf_hash` and `cpf_sha256` are both declared with `contains: [cpf_hash]` and require `hmac` in Silver. Only the first one really has it (P6).
- `campo_07`, `cod_ref`, `protocolo` and `cod_equipamento` are left out of the contract. If the decoys were declared, they would prove nothing.
- Pydantic loads the file with `extra="forbid"`, so a misspelled field is an error. Errors name the file and the field.

### Core interfaces
`ports.py` defines `MetadataSource`, `Profiler`, `ProtectionChecker` and `FindingSink`. Only the definitions belong to this spec. The Databricks versions come in the next one.

### SQL files (R7, R8, R9)
Each table has a `.create.sql`, run once with its tags and masks, and a `.load.sql`, run on every load. If tagging a new table fails, the table is dropped while still empty, so the next load can't mistake it for a finished one.

### Documentation (R16)
Markdown in `docs/`, next to the code. A test fails if a class or function is missing from the code guide.
- **Alternative:** a site generated from docstrings, such as MkDocs. Less to write by hand, but it explains what each function does and not why.
- **Trade-off:** the test proves that every name is covered, not that its explanation is still right.

## CI (R15)

One workflow with separate jobs, which run at the same time: `ruff`, `mypy`, `pytest` (unit), and `gitleaks`. The unit tests include the contract check, the import rule and the synthetic-data rules. CI has no credentials, so integration tests run from the owner's machine and their results go in `validation.md`.

**Import rule (R14):** a test reads each file's imports and fails if `databricks` or `google.cloud` appears outside `adapters/`. It scans `src/` and `scripts/`. There are two exceptions: `ingest/upload.py`, and `scripts/platform_check.py`, a standalone script that the package never imports.

## Risks

- **`secret()` is in preview in Databricks SQL.** T0 tests it, and there is a fallback.
- **Area code 23** is listed as unused by a news source, not an official Anatel list. The number is also never dialled or sent anywhere.
- **Blocking merges needs a public repo,** as far as we know, on a free GitHub account. Decision 1 covers this.
- **Quota:** develop with `--people 500`, and use full size only for validation.

## Decisions (owner, 2026-12-21)

1. **The repo becomes public during T1,** after the secret scan passes. The owner changes the setting.
2. **Disability counts as health data,** so `deficiencia` is `sensivel`. LGPD art. 5, II doesn't name disability, so this is an interpretation.

## Sources (checked 2026-12-21)

- [Databricks `hmac`](https://docs.databricks.com/aws/en/sql/language-manual/functions/hmac)
- [Databricks `secret`](https://docs.databricks.com/aws/en/sql/language-manual/functions/secret)
- [Databricks `COPY INTO`](https://docs.databricks.com/aws/en/sql/language-manual/delta-copy-into)
- [Databricks column masks](https://docs.databricks.com/aws/en/data-governance/unity-catalog/filters-and-masks/manually-apply)
- [Databricks default storage](https://docs.databricks.com/aws/en/storage/default-storage)
- [Unused area codes](https://seucreditodigital.com.br/ddd-52-historia-extincao/)
- [CEP ranges by state](https://ceps.io/faixas-de-cep/)
- [LGPD](https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13709.htm)
