<p align="center">
  <img src="docs/assets/banner.svg" alt="LGPD Sensitive-Data Auditor: finds personal data that isn't where, or how, the data contract says it should be" width="100%">
</p>

<p align="center">
  <a href="https://github.com/leoaucar/lgpd-sensitive-data-auditor/actions/workflows/ci.yml"><img src="https://github.com/leoaucar/lgpd-sensitive-data-auditor/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI status"></a>
  <img src="https://img.shields.io/badge/python-3.12-3776ab" alt="Python 3.12">
  <img src="https://img.shields.io/badge/types-mypy%20strict-2a6db2" alt="Types: mypy strict">
  <img src="https://img.shields.io/badge/data-100%25%20synthetic-2e8b57" alt="Data: 100% synthetic">
</p>

**English** · [Português](README.pt.md)

A company writes down how each piece of personal data should be handled. Then a CPF gets typed into a notes field, someone forgets a mask, and a report shows a group of one person. **Nobody checks every column by hand.**

This project compares a Databricks lakehouse with its **data contract** and Brazil's data protection law, the **LGPD**. Each mismatch goes to a **review queue** with the article it relates to and the evidence behind it. A person decides what to do: the auditor never changes the data.

> [!NOTE]
> **All data here is synthetic.** No CPF in it is officially valid, on purpose. See the [data notice](DATA_NOTICE.md). The legal bases are illustrative, not legal advice.

## Status

| Part | What it adds | |
|---|---|---|
| **Data foundation** | Synthetic lakehouse, data contract, access rules, CI | ✅ Built |
| **Deterministic audit** | Measurements, rules, review queue and a measured score | ✅ Built |
| **AI agent** | Written explanations and proposed fixes, with no access to personal data | ✅ Built |
| **Routine inspections** | A weekly run that shows what is new, open or resolved | ✅ Built |

All four parts are finished. Next comes a review of the texts from ANPD, Brazil's data protection authority. The [roadmap](specs/roadmap.md) has the details.

## How it works

```mermaid
flowchart LR
  G["Synthetic<br/>generator"] --> B["Cloud Storage"] --> BR["🥉 Bronze"]
  BR --> S["🥈 Silver"] --> GO["🥇 Gold"]
  BR --> V["🔒 Vault"]
  S --> A["Auditor"]
  GO --> A
  K["📜 Data contract"] --> A
  A --> Q["Review queue"] --> H["👤 Human decision"]
  Q <--> AI["🤖 AI agent"]
  P["📚 LGPD and policy text"] --> AI
```

The auditor counts inside Databricks and never brings a value out. Rules then compare the counts with the contract. This part uses no AI, and works without it.

An **AI agent** (Gemini) then explains each finding in Portuguese, cites the policy and proposes a fix. It also looks at the columns that nobody declared and no rule recognized. It sees names, tags and counts, never a value, and code checks everything it writes before saving it.

### Every week, without anyone starting it

```mermaid
flowchart LR
  GH["GitHub Actions<br/>every Monday"] --> J["Databricks job<br/>audit"] --> E["AI agent<br/>explains what is new"] --> C["Compare with<br/>earlier audits"] --> I["GitHub Issue<br/>only if needed"]
```

Each finding is **new**, **open**, **reopened**, **resolved** or **not checked**. An issue opens only when a person is needed: something new, something that came back, a decision that no longer fits the data, or a run that failed. [Here is one](https://github.com/leoaucar/lgpd-sensitive-data-auditor/issues/6), from a problem planted as a test.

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

### Result, with rules only

| | |
|---|---|
| **Precision** | 7 of 7 findings were correct |
| **Recall** | 7 of 8 planted problems were found |
| **False alarms** | None, not even on the decoys |

The miss is P8, as predicted before the code was written: no simple rule can tell a health code from a unit code that looks the same. The [full report](eval/reports/day1.md) lists every case, with its evidence.

### Result, with the AI agent

The agent ran three times over the same audit, because its answers vary. Its instructions were fixed before the first run and not changed afterwards.

| | Rules | Agent 1 | Agent 2 | Agent 3 | Flag everything |
|---|---|---|---|---|---|
| **Precision** | 7/7 | 7/8 | 8/8 | 7/7 | 8/10 |
| **Recall** | 7/8 | 7/8 | 8/8 | 7/8 | 8/8 |

"Flag everything" reports every undeclared column without thinking, as a baseline.

- **As a detector, it isn't reliable.** It reported P8 in one run of three, and there it called the column an internal reference code, not health data. In another run it reported a harmless column.
- **As a writer, it is useful but needs checking.** It explained 6, 6 and 7 of the 7 findings. Only 1, 1 and 2 of its 7 texts per run cite an article that our rules' map expects, and some use legal terms wrongly.
- **It is cheap.** Each run took about a minute and cost about $0.02.

So the rules find the problems, the agent drafts the text, and a person decides. The [comparison report](eval/reports/day2.md) has every case.

**This is a small demo, and the problems were planted by the people who wrote the auditor.** The score shows that the method works, not how accurate it would be on real data.

## Safety by design

- **Limits come from the platform, not from good intentions.** The AI agent signs in with its own identity. It can read the review queue and the measurements, but is refused on Bronze, Silver, the vault and every other Gold table, and this is tested on the real workspace.
- **The model never writes SQL.** It has four fixed tools. A citation it didn't look up, a wrong name or a personal number gets its text rejected.
- **Spending has a hard limit.** Each run stops before passing 200,000 tokens in or 20,000 out, about $0.11.
- **CPFs become keyed tokens (HMAC).** The key lives in a secret scope and is only used inside SQL.
- **Errors can't leak data.** A database error can quote the value that caused it, so only the error class is kept.
- **Measurements can't leak data either.** Their model has no field for a raw value.
- **Human work survives.** Reloading keeps the tags and masks that people have added, and a new audit never changes their decisions.
- **"Not checked" is never "clean".** If a table can't be measured, the report says so.
- **A decision covers only what the person saw.** If a rejected finding later holds another kind of data, it is marked and an issue opens.
- **GitHub never gets the owner's login.** It holds one Databricks secret, for an identity that can start the weekly audit but not change it. Google needs no stored key.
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
uv run auditor day1 --source local
```

This generates the data, builds every layer, audits it and writes the report, in about two minutes. It opens a browser to sign in. The findings are in the table `gold.review_queue`.

| Command | What it does |
|---|---|
| `uv run auditor load --source local` | Builds every layer from the generated files |
| `uv run auditor audit` | Measures Silver and Gold, and fills the review queue |
| `uv run auditor changes` | Shows what is new, still open, resolved or back since the audits before |
| `uv run auditor evaluate` | Scores the latest audit and writes `eval/reports/day1.md` |
| `uv run auditor explain --runs 3` | Lets the AI agent explain the latest audit, three times. Needs Google Cloud |
| `uv run auditor explain --missing` | Explains only the findings that have no explanation yet |
| `uv run auditor compare` | Scores the rules and the three agent runs, and writes `eval/reports/day2.md` |
| `uv run auditor reset` | Removes the tables again, including the queue and its decisions |

<details>
<summary>Running the AI agent</summary>

You need a Google Cloud project with the Vertex AI API turned on. Add these to `.env`. `CLOUDSDK_CONFIG` is a folder with a Google login used only for this project, so it never touches your other credentials.

```ini
GOOGLE_CLOUD_PROJECT=
CLOUDSDK_CONFIG=
```

```bash
uv run auditor explain --runs 3
uv run auditor compare
```

Table and column names, tags, counts and policy text are sent to Google. Values are not.

</details>

<details>
<summary>Loading through Google Cloud Storage</summary>

Add these to `.env`:

```ini
GOOGLE_CLOUD_PROJECT=
GCS_BUCKET=
CLOUDSDK_CONFIG=
```

Then run `uv run auditor day1`.

</details>

<details>
<summary>Running it every week</summary>

This needs the [Databricks CLI](https://docs.databricks.com/aws/en/dev-tools/cli/install) and one `databricks auth login`. Then create the job, and start it once:

```bash
uv run auditor deploy
uv run auditor inspect
```

The workflow is in [`inspection.yml`](.github/workflows/inspection.yml). It needs a GitHub environment called `inspection`, and a Google login rule for your own repo. The [architecture page](docs/architecture.md#the-weekly-inspection) explains both.

</details>

## Seeing the results and deciding

| Where | What you see there |
|---|---|
| The table `gold.review_queue`, in the Databricks SQL editor | Every finding, with its evidence and the AI's text. Decisions are made here |
| `uv run auditor changes` | What is new, open, reopened, resolved or not checked |
| The [Actions page](https://github.com/leoaucar/lgpd-sensitive-data-auditor/actions/workflows/inspection.yml) | Whether each weekly run worked |
| [Issues with the label `inspection`](https://github.com/leoaucar/lgpd-sensitive-data-auditor/issues?q=label%3Ainspection) | The runs that needed a person |

```sql
SELECT table_name, column_name, finding_type, summary, explanation, proposed_fix, source, status
FROM lgpd_demo_synthetic.gold.review_queue;
```

`summary` comes from the rules. `explanation` and `proposed_fix` come from the AI, so check them.

Change `status` in `gold.review_queue` to `accepted` or `rejected`, and add your name and a note if you like. Only the status appears in the public issue. If a finding is marked as changed and your answer is still the same, set it to `pending`, wait for the next audit, and decide again.

## Limitations

- **It finds what it has a detector for:** CPFs, phones, plain hashes of CPFs and small groups. Other undeclared columns are listed in the report for a person to check.
- **A few CPFs can go unnoticed.** One random number in 100 looks like a CPF, so a column needs several before it is reported.
- **The measurements run with the owner's login,** because they must see through the masks. A separate identity that can only read would be safer.
- **AI text can be wrong.** The checks prove that a citation exists and was looked up, not that it fits. Every text needs a person.
- **The agent's identity can write to the whole review queue.** Databricks can't limit that to some columns, so only our code keeps it away from human decisions. A separate table for its suggestions would be safer.
- **A week with no run is silent.** GitHub turns off schedules after 60 days without activity in the repo, and then nothing opens an issue. Check the date of the last run on the Actions page.
- **The legal part is illustrative.** Art. 13, paragraph 4 of the LGPD defines pseudonymization for public health studies, and is used here by analogy.

## Built with

**Databricks** (Unity Catalog, Delta tables, SQL warehouse) · **Google Cloud Storage** · **Gemini on Vertex AI** · **Python 3.12** · **Pydantic** · **SQL** · **uv** · **pytest**, **mypy**, **ruff**, **gitleaks** · **GitHub Actions**

## Read more

| Document | What's in it |
|---|---|
| [Architecture](docs/architecture.md) | How it's built, the main decisions and what each one costs |
| [Code guide](docs/code-guide.md) | Every file, class and function |
| [Review questions](docs/learning/review-questions.md) | 70 questions about the design, each with its answer and a link to the code |
| [Roadmap](specs/roadmap.md) | What is done and what comes next |
| [Specs](specs) | Requirements, plans and the result of every check |
| [Constitution](specs/constitution.md) | The rules that everything here must follow |

The project follows **spec-driven development**: each part starts as an approved spec, and it's done only when every requirement has a recorded check. It was built with an AI coding agent under those rules, with the design decisions made and reviewed by a person.
