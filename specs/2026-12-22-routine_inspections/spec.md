# Spec: Routine inspections

- **Status:** implementing
- **Created:** 2026-12-22
- **Day:** 2, tasks T10–T12
- **Depends on:** `2026-12-22-agent_enrichment`

## Problem

An audit runs only when someone remembers to start it, and each one stands alone. The queue keeps every finding ever made, so nobody can tell what is new, what was fixed and what has been waiting for weeks.

## Goal

Every week, the lakehouse is inspected without anyone starting it. People are told what changed since the last inspection, and a failed inspection is as visible as a finding.

## In scope

- Comparing each run with the ones before it.
- A weekly run with no browser login, that can also be started by hand.
- One GitHub Issue when something needs attention.
- A small, limited role for the AI agent in the weekly run.

## Out of scope

- Applying any fix.
- Automated deployment of the lakehouse, and dashboards or email.
- New detectors, and any improvement of the agent's prompt.
- Running against anything other than the synthetic demo catalog.

## Requirements

### What changed
- **R1. Four states.** After each run, every rule finding is **new** (never seen before), **open** (seen last time too, with its age in days), **resolved** (gone) or **reopened** (it was resolved and came back).
- **R2. "Not checked" is never "resolved".** A finding is resolved only if its table was checked in this run, or if the table no longer exists. Otherwise it is shown as **not checked**. A run that stopped halfway is never compared.
- **R3. Human decisions survive.** No change of state touches a status, a name or a note set by a person. The state is shown next to the decision and never replaces it.
- **R3b. A decision covers only what the person saw.** If a different kind of data appears in a finding after a person decided, the decision stays, but the finding is marked **changed since the decision** until a person decides again. For example, a finding rejected because it held only phones now holds CPFs. A different count of the same kind is not a change.
- **R4. Agent findings stay apart.** The rules can't confirm them, so they are listed separately until a person decides. They are never called resolved because the rules didn't see them.
- **R5. Exposure before and after.** Each run shows, next to the run before it: findings by type, undeclared columns, and tables checked out of the total.

### The weekly run
- **R6. Weekly and by hand.** It starts once a week and can also be started by hand. Two runs never overlap.
- **R7. No browser login.** The audit runs as the owner inside Databricks. Whatever starts it uses the restricted identity, which may start that job and see its result, but not change it.
- **R8. Few secrets.** The Google login has no stored key and works only for this repo's main branch. Databricks needs one stored secret, for the restricted identity. Pull requests can't reach either.
- **R9. The agent only writes texts.** In the weekly run it explains rule findings that have no explanation yet. It doesn't look for new problems. If it fails, the inspection still finishes.
- **R10. Limited spending.** The limits of `agent_enrichment` apply to every weekly run. With nothing to explain, no model is called.

### Telling people
- **R11. One issue when needed.** A run with new or reopened findings, with a finding that changed since its decision, or with a failure, opens one GitHub Issue. A run with neither opens none. Repeating a run never opens a second issue for it.
- **R12. Safe to publish.** The issue is labelled as synthetic. It holds names, counts, states and article IDs, never a value, an error message or a text written by AI.
- **R13. Visible failures.** A run that stops, doesn't start or has unchecked tables is reported as such, and its workflow doesn't look successful.

### Everything else still works
- **R14. Nothing breaks.** Every existing command works by hand as before, with the same seven findings and the same score.
- **R15. Documentation.** Both READMEs, the architecture and the code guide describe the weekly run, its identities and what a stolen secret could do. The Day 2 learning notes are written.

## Acceptance

`validation.md` will hold at least one check per requirement. The spec is done when:

- [ ] Between two runs, one problem is fixed by hand and one new one is planted. The second run shows one resolved, one new and the rest open.
- [ ] Undoing the fix makes that finding reopened, with its human decision intact.
- [ ] A rejected finding that gains another kind of data is marked as changed and opens an issue. One with only a different count doesn't.
- [ ] A table that can't be measured leaves its findings as not checked.
- [ ] One run started on GitHub finishes with no browser and opens one issue. Repeating it opens no second one.
- [ ] The restricted identity can start the job and is refused when it tries to change it.
- [ ] With the Google login broken, the inspection still finishes and says that the agent failed.

## Risks

- **The audit may not run as a Databricks job on the Free Edition.** The first task tests this before anything else is built. If it fails, work stops and this spec changes.
- **A scheduled workflow only starts from `main`.** So a pull request must be merged before the schedule can be tested for real. A run started by hand has the same limit the first time.
- **GitHub stops schedules after 60 days without activity** in the repo. Nothing in the project can report a run that GitHub never started, so the README says how to notice.
- **A stolen restricted secret** could change or delete rows in the review queue, start the job, and read the measurements. It couldn't read any personal data.
- **The Google budget only sends alerts** unless the spend cap works. The limits in our code allow at most about $0.11 per run.

## Decisions (owner, 2026-12-22)

1. **The agent's weekly role.** It only explains (R9). In three runs it reported P8 once, for the wrong reason, and raised one false alarm. The alternative is to let it look for problems every week, at the cost of false alarms in the queue.
2. **Findings that a person rejected.** They stay in the comparison, marked as rejected, but open an issue again only if they changed since the decision (R3b). The alternative is to hide them, which could also hide a wrong rejection.
3. **When.** Mondays at about 07:00 in Brasília.
4. **A decision covers only what the person saw** (R3b), added on 2026-12-22.
5. **Where people are told.** Issues in this public repo, which is fine only because the data is synthetic. A real project would need a private repo.
