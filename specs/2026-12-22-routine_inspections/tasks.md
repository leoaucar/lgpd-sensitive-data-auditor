# Tasks: Routine inspections

Do them in order, one at a time. Each ends with its checks from `validation.md` and a list of its `REVIEW:` points.

## Before T10 (owner)

- [x] Merge the pull request of spec 3.
- [x] Create the spend cap for Vertex AI in Google Cloud.

## T10. Can it run without a browser?

**Covers:** R7, R8

- [x] With a throwaway wheel, answer the four questions in `plan.md` about the Databricks job. Record each answer.
- [x] Test the Google login from GitHub, from a throwaway branch. The owner approved this instead of a pull request to `main`.
- [x] Remove the throwaway job, login rule and branches.
- [x] Stop: the owner sees the answers. If one is no, change the spec and plan first.

**Done when:** every open question in `plan.md` has a recorded answer.

**REVIEW:**
- Who the job runs as, and why GitHub never gets the owner's login.
- What a pull request from a stranger could and couldn't reach.

## T11. What changed

**Covers:** R1, R2, R3, R3b, R4, R5, R14

- [x] Write the tests for the states first, including a week that wasn't checked, then `core/history.py`.
- [x] Add `audit.run_findings` and save it in each audit, before the queue.
- [x] Mark findings that changed since the decision.
- [x] Add `auditor changes`, which prints the comparison of the latest run.
- [x] On Databricks: fix one problem and plant another between two runs, undo the fix, and restore the demo.

**Done when:** the first four acceptance points of the spec pass.

**REVIEW:**
- Why "not checked" is never "resolved".
- How the auditor knows what a person saw without writing to their columns.

## T12. The weekly run

**Covers:** R6, R9, R10, R11, R12, R13, R15

- [x] Add `explain --missing`.
- [x] Write the issue's text in `core/notice.py`, with tests for hostile names, then the GitHub adapter.
- [x] Write the job, `auditor inspect` and the workflow, without a schedule.
- [x] Create the real job, and run V12 and V13 on it.
- [ ] Repeat V12 once Databricks' audit log has caught up.
- [x] Stop: the owner approves the pull request that puts the workflow on `main`.
- [x] Start one run by hand, repeat it, and run it once with a broken Google login.
- [x] Switch on the schedule, once the owner confirms the spend cap.
- [x] Update both READMEs, the architecture, the code guide and `tech-stack.md`. Write `docs/learning/day2.md`.
- [x] Give the owner every `REVIEW:` point of the project, this spec's first: the question, an explanation, and a link to the code that implements it.

**Done when:** every check in `validation.md` has been run and recorded.

**REVIEW:**
- What a stolen restricted secret could do.
- How a failed run becomes visible.

## If the day runs long

Cut in this order: the exposure counts (R5), then reopened as its own state. Never cut the permission tests, "not checked", or the check for duplicate issues.
