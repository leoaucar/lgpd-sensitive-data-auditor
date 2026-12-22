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
| V1 | R1 | New, open, resolved and reopened are each decided correctly, with the right age | Unit | not run |
| V2 | R1, R2 | After one unchecked week, a finding is open and not reopened | Unit | not run |
| V3 | R2 | A table that can't be measured leaves its findings as not checked, on Databricks | Integration | not run |
| V4 | R2 | A run that stopped halfway is never compared | Unit | not run |
| V5 | R1, R3 | One problem fixed by hand and one planted between two runs give one resolved, one new and the rest open. Undoing the fix gives reopened, with the decision unchanged | Integration | not run |
| V6 | R3 | No statement added by this spec writes a human column or deletes a row from the queue | Unit | not run |
| V7 | R3b | A rejected finding that gains another kind of data is marked as changed. A different count, or a kind that disappears, is not | Unit | not run |
| V8 | R3b | The mark goes away after a person decides again | Unit | not run |
| V9 | R4 | An agent finding is listed apart and is never called resolved | Unit | not run |
| V10 | R5 | The counts of two made-up runs are correct, side by side | Unit | not run |
| V11 | R6 | Two runs started together don't overlap | Manual | not run |
| V12 | R7 | The job finishes with no browser and runs as the owner, even when the restricted identity started it | Integration | not run |
| V13 | R7 | The restricted identity is refused when it edits the job, its identity or its permissions | Integration | not run |
| V14 | R8 | The workflow has no `pull_request` trigger, the secret is limited to `main`, and no Google key is stored | Unit and manual | not run |
| V15 | R8 | A stored Google key is still refused by `check_google_login` | Unit | not run |
| V16 | R9 | `explain --missing` takes only unexplained rule findings, and no undeclared column | Unit | not run |
| V17 | R9 | With the Google login broken, the inspection finishes and says that the agent failed | Manual | not run |
| V18 | R10 | With nothing to explain, no Gemini client is created. The spec 3 limits still pass | Unit | not run |
| V19 | R10 | The Google spend cap exists, and the plan says what was tested about it | Manual, owner | not run |
| V20 | R11 | New, reopened, changed or failed opens one issue. Only open and resolved ones open none | Unit | not run |
| V21 | R11 | Repeating a run on GitHub opens no second issue | Manual | not run |
| V22 | R12 | The issue holds no CPF, error message, AI text, name of a person or decision note. A hostile column name can't add Markdown or a mention | Unit | not run |
| V23 | R12 | A real issue is searched for every generated CPF, and none is found | Manual | not run |
| V24 | R13 | A job that fails, or never starts, gives an issue and a failed workflow | Unit and manual | not run |
| V25 | R14 | All existing tests pass, and an audit still gives 7 findings, precision 7/7 and recall 7/8 | Unit and integration | not run |
| V26 | R15 | The guide covers all new code, both READMEs match, and the learning notes exist | Unit and manual | not run |

## Answers from T10

None yet.

## Deviations

None yet.
