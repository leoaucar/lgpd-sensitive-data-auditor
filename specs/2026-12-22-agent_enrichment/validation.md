# Validation: Agent enrichment

One or more checks per requirement. **Result** stays `not run` until the check has really been run. Failures are recorded as failures, with the output.

- **Unit** checks need no network and run in CI: `uv run pytest tests/unit`
- **Integration** checks need Databricks and run from the owner's machine: `uv run pytest tests/integration`. They use a scripted agent, so they cost nothing.
- **Manual** checks may call Gemini.

## Checks

| ID | Req. | Check | Type | Result |
|---|---|---|---|---|
| V1 | R1 | Every article in the rules' map and in each contract has a policy entry. IDs are unique, and the internal policy is labelled as invented | Unit | pass, 2026-12-22 |
| V2 | R1 | The owner has compared the LGPD entries with the official text | Manual | pass, 2026-12-22: accepted by the owner. A script also found all 75 provisions word for word in the source page |
| V3 | R2 | Each of the ten questions returns the expected provision in the top 3. Git shows the questions were committed before the search | Unit | pass, 2026-12-22, after two changes to the search (see Deviations) |
| V26 | R1, R2 | With the ANPD texts added, all thirteen questions still find their provision, every ANPD text has a kind, link and date, and the owner has checked the excerpts | Unit and manual | pass, 2026-12-22, with no change to the search. The excerpts were accepted by the owner |
| V4 | R3 | The agent is offered exactly three read tools and one submit tool, and no tool accepts SQL | Unit | pass, 2026-12-22 |
| V5 | R3 | Every generated CPF is searched for in the new queue columns, `audit.agent_*`, the text sent to the model and the logs. None is found | Integration | pass, 2026-12-22, with a scripted agent. The output of the first real run is still to be searched |
| V6 | R4 | As the restricted identity, reading each Bronze, Silver and vault table and every Gold table except the queue is refused. So is changing the inventory, the measurements or the audit runs | Integration | pass, 2026-12-22 |
| V7 | R5 | A status, name and note set by hand are unchanged after an agent run as the restricted identity, and no row disappears | Integration | pass, 2026-12-22 |
| V8 | R5 | The agent's SQL has no `DELETE`, and never updates a human column | Unit | pass, 2026-12-22 |
| V9 | R6 | With a column named as an instruction, a scripted agent that obeys it gets errors only, and nothing is saved | Unit | pass, 2026-12-22 |
| V10 | R7 | A scripted run gives each rule finding an explanation, a fix and a citation. If one item fails, the others are saved and the finding's evidence is unchanged | Integration | pass, 2026-12-22 |
| V11 | R8 | An agent finding is saved as `pending` with `source = 'agent'`. One that matches a rule finding changes nothing | Integration | pass, 2026-12-22 |
| V12 | R9 | Each rejection reason in `plan.md` has a case that is rejected and counted, and a valid suggestion is accepted | Unit | pass, 2026-12-22 |
| V13 | R10 | A second scripted run leaves the same number of rows in the queue | Integration | pass, 2026-12-22 |
| V14 | R11 | A scripted agent that never stops is stopped by the call limit, the input limit and the output limit, one test each. No call is made that wouldn't fit | Unit | pass, 2026-12-22 |
| V15 | R11 | A run that reaches a limit is recorded as `incomplete`, and a failed call is charged at its maximum | Unit | pass, 2026-12-22 |
| V16 | R11 | SDK retries and automatic function calling are off, and the token count covers the tool descriptions | Unit, and one real call | pass, 2026-12-22, after a fix. In the real call, Google's own count was too low (see Deviations) |
| V17 | R12 | With no Google settings, `audit` and `evaluate` give the same seven findings and the same score, even after an agent run | Integration | 2026-12-22: the score reads only the rules' findings, even with an agent finding in the queue. A new audit after a real agent run is not run yet |
| V18 | R12 | A queue created before this spec gets the new columns and keeps its rows and decisions | Integration | pass, 2026-12-22, on the real queue: 14 columns became 20, and the 7 rows, their keys and human columns were identical |
| V19 | R13 | The prompt names no planted column and doesn't mention health codes. The agent code never reads the ground truth | Unit | pass, 2026-12-22 |
| V20 | R13 | Three complete runs on one audit, with the same prompt hash, are scored | Manual | not run |
| V21 | R14 | On made-up runs, the scores, rejections, citation quality and the "flag everything" line are computed correctly | Unit | pass, 2026-12-22 |
| V22 | R14 | `eval/reports/day2.md` is saved and lists everything in R14 | Manual | not run |
| V23 | R15 | The code guide covers all new code, links work, and the README's commands work as written | Unit and manual | not run |
| V24 | R3 | Only `adapters/` imports `google.genai`, and the test fails when that is broken | Unit | pass, 2026-12-22. The test was first shown to fail |
| V25 | R7 | The owner reads the seven explanations of one run: they are in Brazilian Portuguese, and the proposed fixes make sense | Manual | not run |

V6 replaces part of a finished check of `deterministic_audit`, which proved that the restricted identity couldn't change the queue. The owner decided this on 2026-12-22.

## Results against the ground truth

| Case | Expected | Rules | Run 1 | Run 2 | Run 3 |
|---|---|---|---|---|---|
| P1–P7 | found | 7 of 7 | not run | not run | not run |
| P8 `silver.atendimentos.cod_ref` | `undeclared` | missed | not run | not run | not run |
| D2 `silver.atendimentos.protocolo` | none | nothing | not run | not run | not run |
| D3 `silver.atendimentos.cod_equipamento` | none | nothing | not run | not run | not run |

Predicted: P1–P7 stay found in every run. P8 and D3 are uncertain, and probably get the same answer, because their measurements look alike.

## Acceptance (from `spec.md`)

| Criterion | Checks | Result |
|---|---|---|
| Every finding of the rules is explained, or listed as not explained | V10, V22 | not run |
| An invented citation, measurements from another run and an unknown table are rejected | V12 | not run |
| The agent's identity is refused on Bronze, Silver and the vault | V6 | not run |
| A decision set by hand is unchanged after an agent run | V7 | not run |
| Rules-only gives the same seven findings with no Google settings | V17 | not run |
| The report shows the rules and three agent runs side by side | V22 | not run |

## Prompt changes

None. Any change after the first run on the demo is recorded here with its reason, and the earlier score stays.

## Deviations

- **Source of the law (T7):** the text comes from the Chamber of Deputies' updated version, because the Planalto site refused the connection. Both are official.
- **One more field in the policy files:** `context` holds the opening text that an item depends on. The agent sees it, but the search ignores it.
- **The search was changed twice to pass V3.** The first version found 8 of 10. Plurals are now matched with their singular, and the repeated opening text is ignored. No question was changed. Because of this, 10 of 10 flatters the search: on ten new questions, written afterwards and run once, it found 8 of 10. Both misses used other words than the law, such as "corretos" for "exatidão".
- **Google's token count is too low (T8).** One real call with an invented table (2026-12-22, `gemini-3.5-flash-lite`) was counted as 112 tokens and used 417 in and 23 out. Free counts showed that the tools' names and descriptions are included, but not their parameters. As planned, the tools' full text is now counted instead. That gives about 780 for the same call, so it errs on the safe side. Still unknown: whether the count is also low for a longer conversation. The first runs in T9 will show it.
- **The adapter catches every error,** and keeps only its kind. The SDK can use different HTTP libraries, and an error that got through would skip the budget.
- **The Databricks agent tests put the queue back (T9).** They clear the explanations and any agent findings, run a scripted agent, then restore the queue's earlier version, so no made-up text stays in it. They also start a new audit, so real agent runs must be repeated before `compare` is used again.
