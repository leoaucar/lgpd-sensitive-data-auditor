# Validation: Routine inspections

One or more checks per requirement. A failed check is recorded as failed, with its output.

## How to run

```bash
uv run pytest tests/unit
uv run pytest tests/integration/test_history.py
uv run pytest tests/integration/test_job.py
```

The manual checks on GitHub need the workflow on `main`.

## Checks

| ID | Covers | Check | Type | Result |
|---|---|---|---|---|
| V1 | R1 | New, open, resolved and reopened are each decided correctly, with the right age | Unit | Pass |
| V2 | R1, R2 | After one unchecked week, a finding is open and not reopened | Unit | Pass |
| V3 | R2 | A table that can't be measured leaves its findings as not checked, on Databricks | Integration | Pass. A view that fails with a cast error left its finding as not checked, with one table fewer checked |
| V4 | R2 | A run that stopped halfway is never compared | Unit | Pass |
| V5 | R1, R3 | One problem fixed by hand and one planted between two runs give one resolved, one new and the rest open. Undoing the fix gives reopened, with the decision unchanged | Integration | Pass. `deficiencia` fixed and `sexo` planted: 1 resolved, 1 new, 6 open. Undone: reopened, with its decision, name and note intact |
| V6 | R3 | No statement added by this spec writes a human column or deletes a row from the queue | Unit | Pass |
| V7 | R3b | A rejected finding that gains another kind of data is marked as changed. A different count, or a kind that disappears, is not | Unit | Pass, also on Databricks: a rejected column with phones was marked once it held CPFs too |
| V8 | R3b | The mark goes away after a person decides again | Unit | Pass |
| V9 | R4 | An agent finding is listed apart and is never called resolved | Unit | Pass |
| V10 | R5 | The counts of two made-up runs are correct, side by side | Unit | Pass, also on Databricks. A run from before this spec shows "findings not recorded" (see Deviations) |
| V11 | R6 | Two runs started together don't overlap | Manual | Pass. Two inspections started 3 seconds apart: the second waited, and began 8 seconds after the first ended |
| V12 | R7 | The job finishes with no browser and runs as the owner, even when the restricted identity started it | Integration | Pass, one part pending. On 2026-12-22 `auditor inspect`, signed in as the restricted identity, ran the job in 1m39s with no browser. It ran as the owner, with the deployed commit and the same 7 findings. Still to confirm in Databricks' audit log, which was about 80 minutes behind at the last try: who started it |
| V13 | R7 | The restricted identity is refused when it edits the job, its identity or its permissions | Integration | Pass. Refused: editing the job, changing who it runs as, raising its own permission, reading or writing the job's settings. A run with a parameter stopped before any audit |
| V14 | R8 | The workflow has no `pull_request` trigger, the secret is limited to `main`, and no Google key is stored | Unit and manual | Pass. The secrets are in an environment that only `main` can use, and Google's rule was read back: this repo, `main` and this workflow file |
| V15 | R8 | A stored Google key is still refused by `check_google_login` | Unit | Pass |
| V16 | R9 | `explain --missing` takes only unexplained rule findings, and no undeclared column | Unit | Pass |
| V17 | R9 | With the Google login broken, the inspection finishes and says that the agent failed | Manual | Pass. With a wrong login address, the audit finished, issue #7 says that the agent failed, and the workflow ended as failed |
| V18 | R10 | With nothing to explain, no Gemini client is created. The spec 3 limits still pass | Unit | Pass, also on the real queue: nothing to explain, and no model called |
| V19 | R10 | The Google spend cap exists, and the plan says what was tested about it | Manual, owner | Pass. The owner created the cap and confirmed it on 2026-12-22. Not checked by the agent, which has no access to billing |
| V20 | R11 | New, reopened, changed or failed opens one issue. Only open and resolved ones open none | Unit | Pass |
| V21 | R11 | Repeating a run on GitHub opens no second issue | Manual | Pass. A planted problem opened issue #6. The next inspection found the same problem and opened none |
| V22 | R12 | The issue holds no CPF, error message, AI text, name of a person or decision note. A hostile column name can't add Markdown or a mention | Unit | Pass |
| V23 | R12 | A real issue is searched for every generated CPF, and none is found | Manual | Pass. Issue #6 searched for all 10,000 CPFs: none found. The same search finds one that is added on purpose |
| V24 | R13 | A job that fails, or never starts, gives an issue and a failed workflow | Unit and manual | Pass in unit tests for a job that fails, never starts or never ends. On GitHub, a failed step (V17) opened an issue and failed the workflow. A job that fails wasn't tried on GitHub |
| V25 | R14 | All existing tests pass, and an audit still gives 7 findings, precision 7/7 and recall 7/8 | Unit and integration | T11 part, pass: 350 unit tests and 31 on Databricks. A real audit gives 7 findings, 7/7 and 7/8. `test_lakehouse.py` not run. After T12, pass: 413 unit tests, and the same 31 on Databricks once one test was corrected (see Deviations). The score is the same: 7/7 and 7/8 |
| V26 | R15 | The guide covers all new code, both READMEs match, and the learning notes exist | Unit and manual | Pass. `test_docs.py` checks that the guide names all code, that both READMEs share commands, links and scores, and that each of the 70 `REVIEW:` points has a question linking to its line. `day2.md` was written |

## Answers from T10

Tested on 2026-12-22 with a throwaway package, job, login rule and two branches, all removed afterwards. V12 and V13 repeat the job tests on the real job.

| Question | Answer |
|---|---|
| Does a wheel task run on the Free Edition, with its packages? | Yes. Python 3.12.3, 31 to 47 seconds per run, all six packages installed from the internet |
| Does `WorkspaceClient()` sign in as the owner with no browser? | Yes, both for the API and for SQL on the warehouse |
| Can the restricted identity start the job? | Refused before the grant, allowed with `CAN MANAGE RUN`. It can also read how the run ended |
| Can it change the job? | No. Refused: editing the job, changing who it runs as, raising its own permission, replacing the package, deleting the job |
| Does a run it starts still run as the owner? | Yes, both for the API and for SQL |
| Can it pass its own parameters? | **Yes.** Databricks accepted one and handed it to the code |
| Does Vertex AI accept the direct login from GitHub? | Yes, for calling Gemini and for counting tokens. No service account in between, and no stored key |
| How small can its permission be? | One: `aiplatform.endpoints.predict`. With it, listing buckets and login rules is refused (HTTP 403) |
| Is another branch of the same repo refused? | Yes, by Google, before it gets any login |

Three consequences for T12:

- **Parameters:** Databricks doesn't block them, so our entry point must refuse to run if it gets any. A test covers it.
- **Package versions:** the job installed a newer `databricks-sdk` (0.180.0) than the locked one. The job must list the exact versions from `uv.lock`.
- **First run:** Gemini refused the first call, 403, because the new permission hadn't taken effect. The same run repeated about 90 seconds later passed. After setting up the real login, wait a few minutes before testing it.

**Not tested:** a pull request from a fork, and the condition on the workflow file. The test rule checked the repository ID and the branch only.

## Deviations

- **A wrong zero (T11).** The first real `auditor changes` showed "0 findings" for a run from before this spec. Its findings were never saved, so the right answer is "unknown". Fixed, with a test that fails without the fix.
- **`test_lakehouse.py` wasn't run in T11.** It needs `auditor reset` first, which would delete the queue and its explanations. T11 adds one table and doesn't change how the lakehouse is built.
- **All tests that audit now restore the demo.** Before, their runs stayed in the history, and `auditor changes` would have compared real runs with test ones.
- **`creator_user_name` isn't who started a run (T12).** The first version of V12 failed because of it: Databricks fills it with the owner of the job. The check now reads the audit log.
- **The package list wasn't being uploaded (T12).** In `databricks.yml`, `sync.exclude` wins over `sync.include`. A dry run showed it before anything was created. The file now has its own folder, `deploy/`.
- **The planted `sexo` finding stays in the queue**, as resolved. The auditor never deletes a row, and that inspection was a real one.
- **A test assumed that `sexo` had never had a finding (T12).** After inspection 2, `test_v5` failed: the auditor called `sexo` reopened, which was right. The test now plants its problem in `cep`. All 7 tests of that file passed afterwards.
- **V12 was run once at the same time as an inspection** and failed, because it expects no new audit while it runs. Alone, it passes.

## Inspections on GitHub (2026-12-22)

| Run | What was different | Agent | Issue | Ended as |
|---|---|---|---|---|
| 1 | Nothing | Nothing to explain, no model called | None | Success |
| 2 | One problem planted | Explained 1 of 1 | #6, one new finding | Success |
| 3 | Started together with run 2 | Nothing to explain | None | Success |
| 4 | Problem undone, Google login broken, one explanation removed | Failed, 0 of 1 | #7, agent failed | Failure, as expected |
| 5 | Login fixed | Explained 1 of 1 | None | Success |

Each took under two minutes. The two explanations used 7,321 tokens in and 554 out, about $0.004.
