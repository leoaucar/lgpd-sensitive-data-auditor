# Plan: Routine inspections

How the requirements in [`spec.md`](spec.md) are met. T10 tested what the docs don't settle, before anything else was built.

## Overview

```mermaid
flowchart LR
  T["GitHub Actions<br/>weekly or by hand"] -- "restricted identity" --> J["Databricks job<br/>audit, as the owner"]
  J --> DB[("audit tables<br/>and review queue")]
  T --> E["explain<br/>unexplained findings only"] --> DB
  DB --> C["compare runs<br/>in core/"] --> I["GitHub Issue<br/>only if needed"]
```

One workflow with four steps: start the job and wait, explain, compare, tell people. A failed `explain` doesn't stop the next steps.

## Files

| File | Status | Purpose |
|---|---|---|
| `core/history.py` | new | Decides the state of each finding. No platform code |
| `core/notice.py` | new | Writes the issue's title and text |
| `adapters/databricks/history.py` | new | Reads the saved runs and decisions |
| `adapters/databricks/job.py` | new | Starts the job, waits and reads how it ended |
| `adapters/github/issues.py` | new | Finds or opens the issue |
| `sql/audit/tables.sql` | changed | Adds `audit.run_findings` |
| `databricks.yml`, `deploy/job-requirements.txt` | new | The job, as an Asset Bundle, and its exact package versions |
| `job.py`, `scripts/build_hook.py` | new | What the job runs, and the commit written into the wheel |
| `.github/workflows/inspection.yml` | new | The weekly run |
| `cli.py` | changed | `changes`, `explain --missing`, `inspect` (starts the job and waits), `notify` (opens the issue) and `deploy` (creates or updates the job) |
| `core/models.py`, `core/rules.py` | changed | A finding carries the `kinds` that the detectors found |

## Which findings each run had

The queue keeps only the first and last run of a finding, which can't tell "open" from "reopened". So each audit also adds one row per finding to a new table.

`audit.run_findings`: `run_id`, the four key columns, `article_id`, `kinds`, `status_seen`.

- `kinds` lists what the detectors found, such as `cpf+phone`, or is empty when the finding isn't about detected data. It never holds a value.
- It is written before the queue's `MERGE`, so a run that stops halfway stays `running` and is ignored.
- The restricted identity can read it, like the other audit tables, but not write it.
- **Alternative:** Delta's own table history. It would need no new table, but old versions are cleaned up.
- **Runs from before this spec** have no rows. The first run after it is the starting point, so its findings use `first_seen_run` from the queue and none is called new by mistake.

## The states (`core/history.py`)

A pure function: `compare(runs, coverage, tables) -> list[Change]`. Only finished runs count, in order of time.

| In this run | In the last run that checked its table | Seen before that | State |
|---|---|---|---|
| yes | yes | | open |
| yes | no | yes | reopened |
| yes | no | no | new |
| no, table checked or gone | yes | | resolved |
| no, table not checked | yes | | not checked |

- **Compared with the last run that checked the table,** not simply the last run. Otherwise one unchecked week would make every finding there look reopened.
- **Stale declarations** come from the inventory and not from measurements, so they count as checked in every finished run.
- **Age** counts from the run in which the finding was new or last reopened.
- A resolved finding is listed once, in the run where it disappears.

## Changed since the decision (R3b)

The auditor must know what the person saw, without writing to their columns. It compares the `kinds` of this run with the `kinds` of the run that was current when the decision was made.

- **When was that?** The queue has no date for a decision. Each audit therefore saves a copy of `status` in `audit.run_findings` as `status_seen`. The first run that sees a new status fixes the reference: the run before it.
- **Changed** means that this run has a kind that the reference didn't have. A kind that disappears is not a change that needs a person.
- **Known limit:** if a person decides, then changes the note but not the status, the auditor can't see a second decision. Setting the status to `pending` and deciding again a run later works. The guide for reviewers says so.
- **Alternative:** a decision date filled in by the person. Exact, but easy to forget.

## The Databricks job

- **What runs:** the project's own wheel, with a small entry point that calls the same `audit()` as the command. There is one audit, not two.
- **Runs as the owner,** who created it. The restricted identity gets only `CAN MANAGE RUN`, which can start and cancel a run. It can't edit the job or its identity.
- **No parameters.** Databricks lets whoever starts the job pass some (tested in T10), so the entry point stops if it gets any.
- **Exact package versions,** taken from `uv.lock`. Otherwise the job installs newer ones than we tested.
- **`max_concurrent_runs: 1`,** and a concurrency group in the workflow (R6).
- **Settings:** the job needs the warehouse ID and the restricted identity's ID. Neither is a secret, but the job takes no parameters. They are kept in the owner's secret scope, which already holds the CPF key and which the restricted identity can't read.
- **Files:** contracts, policy and SQL are read from the repo folder today. They must travel inside the wheel. `uv_build` can't include folders outside `src/`, so the build tool becomes `hatchling` (approved on 2026-12-22). A test opens the wheel and looks for them.
- **Alternative:** give GitHub the owner's token. Simpler, but one leaked secret would then open everything.

**Tested in T10, all four answered yes** (details in `validation.md`):
1. A wheel task runs on the Free Edition, and its packages can be installed. Outbound internet there is limited.
2. `WorkspaceClient()` inside the job signs in as the owner with no browser.
3. The restricted identity can be given `CAN MANAGE RUN`, can start the job, and is refused when it edits it.
4. A run started by it still runs as the owner.

If 1 or 2 fails, stop and change the spec. The first alternative to propose is a notebook task that reads the code from workspace files.

## Google login from GitHub

- Workload Identity Federation: GitHub proves which repo and branch is running, and Google gives a short-lived login. Nothing is stored.
- The condition requires this repository's numeric ID, `refs/heads/main` and the inspection workflow.
- Setting it up switches on four free Google services: IAM, IAM credentials, token exchange (STS) and Resource Manager.
- The federated identity gets one custom role with one permission, `aiplatform.endpoints.predict`.
- **Tested in T10:** Vertex AI accepts this login directly, so there is no service account in between.
- The login lasts minutes, and one spec 3 run took about one. The step is placed right before `explain`.
- `check_google_login` refuses `GOOGLE_APPLICATION_CREDENTIALS`, which this login sets. It will accept it only for a federated login to this project, with a test that a stored key is still refused.

## Limits on Google spending

| Layer | What it does | Stops spending? |
|---|---|---|
| Our code | 200,000 tokens in and 20,000 out per run, checked before each call | Yes, at about $0.11 per run |
| Our schedule | One run a week, never two at once | Yes, for normal use |
| Spend cap for Vertex AI | Google pauses the service for the rest of the month | Yes, with some delay |
| Token quota | Set to 1 token a day as a test, and calls still worked over three minutes later. Removed | **No** |

**Suggested cap:** about US$ 2 a month. Normal use is about $0.10 (five runs at $0.02), and the most our code allows is about $0.55. Google says the cap has some delay, so it isn't exact.

**Everything else the project uses:**

| Service | Can it cost money? | What limits it |
|---|---|---|
| Vertex AI | Yes, the only one with a real risk | The table above |
| Cloud Storage | Cents at most. The files are small, and the weekly run doesn't use the bucket | The budget alert for the whole project. Google has no spend cap for it |
| Databricks Free Edition | No, it has no billing | Over quota, it stops for the day. The job gets a time limit and never runs twice at once |
| GitHub Actions | No, it is free for public repos | A time limit on the workflow |

So the existing alerts-only budget stays, for the whole project, and the Vertex AI cap is a second budget next to it.

The workflow's schedule is switched on only after the owner confirms the spend cap.

## The agent in the weekly run

`auditor explain --missing` takes only rule findings of the latest run with no explanation, and lists no undeclared columns. With an empty list it ends before creating a Gemini client. The prompt doesn't change.

## The issue

- **Title:** `[SYNTHETIC] Inspection 2026-12-28: 1 new, 0 reopened, 5 open`.
- **Body:** the counts of R5, then tables of new, reopened, changed, resolved and not-checked findings. Each line has names, type, article, age and the person's status, but not `decided_by` or the note, which could name someone.
- **No duplicates:** a hidden marker in the body, with the audit's run ID if there are findings to tell, or the workflow run's ID if there is only a failure. Before opening an issue, open and closed ones are searched for that marker.
- **A run that fails before it has a run ID** uses the workflow run's ID as the marker.
- **Decisions** are shown as `pending`, `accepted` or `rejected`. The column is free text, so anything else is shown only as "decided".
- **A rejected finding that comes back unchanged** opens no issue, following decision 2 of the spec.
- Names are placed inside code marks and cleaned, because a column name could hold Markdown or an `@mention`.
- It uses GitHub's own temporary token, with permission to write issues and nothing else.

## Workflow safety

- Triggers: `schedule` (Mondays at 10:07 UTC, which is 07:07 in Brasília) and `workflow_dispatch`. Never `pull_request`.
- The Databricks secret sits in a GitHub environment that only `main` can use.
- Permissions: `contents: read`, `id-token: write`, `issues: write`. Actions are pinned to a commit.
- If any step fails, the last step still opens the issue, and the workflow ends as failed (R13).

## Data model changes

Only `audit.run_findings` is new. The review queue doesn't change.

## Risks

- **The Free Edition may refuse part of T10.** That is why it comes first, with throwaway code.
- **A decision made between two runs is dated to the earlier run.** If the data changed in between, the person may have seen either version. The auditor then marks it as changed, which is the safe side.
- **The demo's queue is real work.** Tests that change it restore it, as in spec 3.

## Sources (checked 2026-12-22)

- [Databricks job privileges](https://docs.databricks.com/aws/en/jobs/privileges)
- [Python wheel tasks](https://docs.databricks.com/aws/en/jobs/python-wheel) and [serverless dependencies](https://docs.databricks.com/aws/en/compute/serverless/dependencies)
- [Free Edition limits](https://docs.databricks.com/aws/en/getting-started/free-edition-limitations)
- [Google auth action](https://github.com/google-github-actions/auth)
- [Spend caps](https://docs.cloud.google.com/billing/docs/how-to/budgets-spend-caps)
- [GitHub schedules](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)
