<p align="center">
  <img src="docs/assets/banner.svg" alt="LGPD Sensitive-Data Auditor: finds personal data that isn't where, or how, the data contract says it should be" width="100%">
</p>

<p align="center">
  <a href="https://github.com/leoaucar/lgpd-sensitive-data-auditor/actions/workflows/ci.yml"><img src="https://github.com/leoaucar/lgpd-sensitive-data-auditor/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI status"></a>
  <img src="https://img.shields.io/badge/python-3.12-3776ab" alt="Python 3.12">
  <img src="https://img.shields.io/badge/types-mypy%20strict-2a6db2" alt="Types: mypy strict">
  <img src="https://img.shields.io/badge/data-100%25%20synthetic-2e8b57" alt="Data: 100% synthetic">
</p>

A company writes down how each piece of personal data should be handled. Then a CPF gets typed into a notes field, someone forgets a mask, and a report shows a group of one person. **Nobody checks every column by hand.**

This project compares a Databricks lakehouse with its **data contract** and Brazil's data protection law, the **LGPD**. Each mismatch goes to a **review queue** with the article it relates to and the evidence behind it. A person decides what to do: the auditor never changes the data.

> [!NOTE]
> **All data here is synthetic.** No CPF in it is officially valid, on purpose. See the [data notice](DATA_NOTICE.md). The legal bases are illustrative, not legal advice.

## Status

| Part | What it adds | |
|---|---|---|
| **Data foundation** | Synthetic lakehouse, data contract, access rules, CI | ✅ Built |
| **Deterministic audit** | Measurements, rules, review queue and a measured score | 🔜 Next |
| **AI agent** | Written explanations and proposed fixes, with read-only access | Planned |

## How it works

```mermaid
flowchart LR
  G["Synthetic<br/>generator"] --> B["Cloud Storage"] --> BR["🥉 Bronze"]
  BR --> S["🥈 Silver"] --> GO["🥇 Gold"]
  BR --> V["🔒 Vault"]
  S -.-> A["Auditor"]
  GO -.-> A
  K["📜 Data contract"] -.-> A
  A -.-> Q["Review queue"] -.-> H["👤 Human decision"]
```

Dotted arrows are the next part to be built.

## Can it be trusted? Eight traps and three decoys

An auditor can only be graded if the right answers are known. The demo data has eight planted problems, and three harmless columns made to look suspicious.

| | Hidden in the data | Expected finding |
|---|---|---|
| P1 | Disability data with no tag or mask | `unprotected` |
| P2 | Raw CPFs copied into Silver | `wrong_layer` |
| P3 | CPFs and phones typed into free-text notes | `undeclared` |
| P4 | CPFs in a column called `campo_07` | `undeclared` |
| P5 | An aggregate with groups of one person | `too_identifiable` |
| P6 | CPFs "protected" by a plain hash, which can be reversed | `unprotected` |
| P7 | A column in the contract that doesn't exist | `stale_declaration` |
| P8 | Health codes in a column called `cod_ref` | `undeclared` |
| D1–D3 | A keyed hash, random 11-digit numbers, codes that only look medical | none |

P8 is there to be missed at first: no simple rule can see it, and the report will say so.

## Safety by design

- **Limits come from the platform, not from good intentions.** The identity for the AI agent is refused on Bronze, Silver and the vault, and this is tested on the real workspace.
- **CPFs become keyed tokens (HMAC).** The key lives in a secret scope and is only used inside SQL.
- **Errors can't leak data.** A database error can quote the value that caused it, so only the error class is kept.
- **Measurements can't leak data either.** Their model has no field for a raw value.
- **Human fixes survive.** Reloading keeps the tags and masks that people have added.
- **No invented number belongs to a real person.** Every 11-digit number is checked, not only the CPFs.

## Try it

**Without any account**, with [uv](https://docs.astral.sh/uv/) installed:

```bash
git clone https://github.com/leoaucar/lgpd-sensitive-data-auditor.git
cd lgpd-sensitive-data-auditor
uv sync
uv run pytest tests/unit
uv run auditor generate --seed 42 --people 10000
```

**With a free [Databricks](https://www.databricks.com/learn/free-edition) workspace**, create a service principal with an OAuth secret, then a `.env` file:

```ini
DATABRICKS_HOST=
DATABRICKS_WAREHOUSE_ID=
RESTRICTED_CLIENT_ID=
RESTRICTED_CLIENT_SECRET=
```

```bash
uv run auditor load --source local
```

This builds every layer and prints the row counts. It opens a browser to sign in. `uv run auditor reset` removes the tables again.

<details>
<summary>Loading through Google Cloud Storage</summary>

Add these to `.env`. `CLOUDSDK_CONFIG` is a folder with a Google login used only for this project, so it never touches your other credentials.

```ini
GOOGLE_CLOUD_PROJECT=
GCS_BUCKET=
CLOUDSDK_CONFIG=
```

Then run `uv run auditor load`.

</details>

## Built with

**Databricks** (Unity Catalog, Delta tables, SQL warehouse) · **Google Cloud Storage** · **Python 3.12** · **Pydantic** · **SQL** · **uv** · **pytest**, **mypy**, **ruff**, **gitleaks** · **GitHub Actions**

## Read more

| Document | What's in it |
|---|---|
| [Architecture](docs/architecture.md) | How it's built, the main decisions and what each one costs |
| [Code guide](docs/code-guide.md) | Every file, class and function |
| [Specs](specs) | Requirements, plans and the result of every check |
| [Constitution](specs/constitution.md) | The rules that everything here must follow |

The project follows **spec-driven development**: each part starts as an approved spec, and it's done only when every requirement has a recorded check. It was built with an AI coding agent under those rules, with the design decisions made and reviewed by a person.
