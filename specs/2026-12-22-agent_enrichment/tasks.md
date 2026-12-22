# Tasks: Agent enrichment

Do them in order, one at a time. Each ends with its checks from `validation.md` and a list of its `REVIEW:` points.

## T7. Policy and search

**Covers:** R1, R2

- [x] Write `eval/policy_questions.yaml` with ten questions and their expected provisions, and commit it first.
- [x] Write `policy/lgpd.yaml` from the official text, and `policy/internal_policy.yaml`, labelled as invented.
- [x] Owner checks the LGPD text and the internal policy.
- [x] Write the loader and the search in `agent/policy.py`, with tests first.

**Done when:** all ten questions return the expected provision in the top 3, and every article cited by the rules or a contract has an entry.

**REVIEW:**
- The policy text and its IDs.
- How BM25 scores a text, and what it can't find.

## T7b. ANPD texts

**Covers:** R1, R2. Added by the owner on 2026-12-22.

- [x] Add three questions, and commit them first.
- [x] Add LGPD arts. 48 and 49, and the ANPD excerpts, with their kind, link and date.
- [x] Owner checks the excerpts.

**Done when:** all thirteen questions return the expected provision in the top 3, with no change to the search.

**REVIEW:**
- Which excerpts were chosen, and how much weight each kind carries.

## T8. Tools, checks and limits

**Covers:** R3, R6, R9, R11. No call uses the demo's findings yet.

- [x] Add `google-genai` and extend the import-rule test, first showing that it fails.
- [x] Separate the Google project and bucket settings.
- [x] Write the `LLMClient` and `LLMChat` interfaces, and the scripted fake for tests.
- [x] Write the tools, the checks and the budget, with tests first.
- [x] Write the Vertex adapter, with retries and automatic function calling off.
- [x] Confirm with one small real call whether the token count includes the tool descriptions, and record it.

**Done when:** every rejection reason has a test, a hostile column name gains nothing, and a scripted agent that never stops is stopped by the budget and by the step limit.

**REVIEW:**
- Why a citation must have been retrieved in the same conversation.
- How the budget stops a call before it is made.
- Why column names are data.

## T9. Agent loop, saving and comparison

**Covers:** R4, R5, R7, R8, R10, R12, R13, R14, R15

- [x] Add the queue columns, the two tables and the grants, keeping existing rows and decisions.
- [x] Set `source` in the rules' `MERGE`, and make `evaluate` read only the rules' findings.
- [x] Write the two agent `MERGE` statements.
- [x] Replace the test that the restricted identity can't change the queue with the test in R5.
- [x] Write the prompt and the loop, using the library contract and the fake. Commit them.
- [x] Stop: owner approves the first real run on the demo.
- [x] Run `auditor explain --runs 3`, then `auditor compare`.
- [x] Update the README, architecture, code guide, `tech-stack.md`, and the commands and language rule in `AGENTS.md`.

**Done when:** every acceptance check in `validation.md` has been run and recorded.

**REVIEW:**
- What the agent's `MERGE` statements may and may not change.
- Which identity does what, and what a stolen agent password could do.
- What the comparison proves, next to "flag everything".

## T9b. READMEs in two languages

**Covers:** R16. Added by the owner on 2026-12-22.

- [x] Move the full text to `README.en.md`, translate it in `README.pt.md`, and make `README.md` a short page that links to both.
- [x] Test that both have the same commands, links and scores.

**Done when:** V27 passes.

## Closing the spec

- [x] Run every check in `validation.md` at full size and record the real results.
- [x] Owner accepts, and the status becomes `done`.

## If the day runs long

Cut in this order: the internal policy down to three provisions, then the cost line in the report. Never cut the permission tests, the citation checks or the budget tests.
