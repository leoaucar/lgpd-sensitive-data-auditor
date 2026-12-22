# Validation: Agent enrichment

One or more checks per requirement. **Result** stays `not run` until the check has really been run. Failures are recorded as failures, with the output.

- **Unit** checks need no network and run in CI: `uv run pytest tests/unit`
- **Integration** checks need Databricks and run from the owner's machine: `uv run pytest tests/integration`. They use a scripted agent, so they cost nothing.
- **Manual** checks may call Gemini.

## Checks

| ID | Req. | Check | Type | Result |
|---|---|---|---|---|
| V1 | R1 | Every article in the rules' map and in each contract has a policy entry. IDs are unique, and the internal policy is labelled as invented | Unit | not run |
| V2 | R1 | The owner has compared the LGPD entries with the official text | Manual | not run |
| V3 | R2 | Each of the ten questions returns the expected provision in the top 3. Git shows the questions were committed before the search | Unit | not run |
| V4 | R3 | The agent is offered exactly three read tools and one submit tool, and no tool accepts SQL | Unit | not run |
| V5 | R3 | Every generated CPF is searched for in the new queue columns, `audit.agent_*`, the text sent to the model and the logs. None is found | Integration | not run |
| V6 | R4 | As the restricted identity, reading each Bronze, Silver and vault table and every Gold table except the queue is refused. So is changing the inventory, the measurements or the audit runs | Integration | not run |
| V7 | R5 | A status, name and note set by hand are unchanged after an agent run as the restricted identity, and no row disappears | Integration | not run |
| V8 | R5 | The agent's SQL has no `DELETE`, and never updates a human column | Unit | not run |
| V9 | R6 | With a column named as an instruction, a scripted agent that obeys it gets errors only, and nothing is saved | Unit | not run |
| V10 | R7 | A scripted run gives each rule finding an explanation, a fix and a citation. If one item fails, the others are saved and the finding's evidence is unchanged | Integration | not run |
| V11 | R8 | An agent finding is saved as `pending` with `source = 'agent'`. One that matches a rule finding changes nothing | Integration | not run |
| V12 | R9 | Each rejection reason in `plan.md` has a case that is rejected and counted, and a valid suggestion is accepted | Unit | not run |
| V13 | R10 | A second scripted run leaves the same number of rows in the queue | Integration | not run |
| V14 | R11 | A scripted agent that never stops is stopped by the call limit, the input limit and the output limit, one test each. No call is made that wouldn't fit | Unit | not run |
| V15 | R11 | A run that reaches a limit is recorded as `incomplete`, and a failed call is charged at its maximum | Unit | not run |
| V16 | R11 | SDK retries and automatic function calling are off, and the token count covers the tool descriptions | Unit, and one real call | not run |
| V17 | R12 | With no Google settings, `audit` and `evaluate` give the same seven findings and the same score, even after an agent run | Integration | not run |
| V18 | R12 | A queue created before this spec gets the new columns and keeps its rows and decisions | Integration | not run |
| V19 | R13 | The prompt names no planted column and doesn't mention health codes. The agent code never reads the ground truth | Unit | not run |
| V20 | R13 | Three complete runs on one audit, with the same prompt hash, are scored | Manual | not run |
| V21 | R14 | On made-up runs, the scores, rejections, citation quality and the "flag everything" line are computed correctly | Unit | not run |
| V22 | R14 | `eval/reports/day2.md` is saved and lists everything in R14 | Manual | not run |
| V23 | R15 | The code guide covers all new code, links work, and the README's commands work as written | Unit and manual | not run |
| V24 | R3 | Only `adapters/` imports `google.genai`, and the test fails when that is broken | Unit | not run |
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

None yet.
