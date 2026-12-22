# Spec: Agent enrichment

- **Status:** done
- **Created:** 2026-12-22
- **Day:** 2, tasks T7–T9
- **Depends on:** `2026-12-21-deterministic_audit`
- **Next spec:** `routine_inspections` (Day 2, written after this one is validated)

## Problem

The review queue says what is wrong, but in one fixed sentence. A reviewer still has to work out why it matters, what the law says and what to do. The rules also can't see a problem that no detector recognizes, such as P8.

## Goal

An AI agent adds a cited explanation and a proposed fix to each finding, and may report problems the rules missed. It never sees personal data, never applies a fix, and is compared fairly with the rules.

## In scope

- A policy text that can be cited, and a search over it.
- The agent, its tools and its limits.
- Checking what the agent writes before it is saved.
- A comparison of rules and agent against the same ground truth.

## Out of scope

- Comparing runs over time, scheduling and GitHub Issues (next spec).
- Applying any fix. That is always a human's job.
- New detectors, or any change to the rules or their thresholds.
- Showing the agent raw values, samples or masked data.

## Requirements

### Policy
- **R1. Citable policy.** The policy text covers LGPD arts. 5, 6, 7, 11, 12, 13 §4, 23, 37, 46, 48 and 49, a few excerpts from ANPD, and one invented internal policy, labelled as invented. Each provision has a stable ID and says what it is: law, guidance, a decision in one case, or internal. ANPD texts also carry a link and the date they were checked. Every article cited by the rules or by a contract is included.
- **R2. Useful search.** Ten test questions, written before the search exists, and three more, written before the ANPD excerpts are added, each return the right provision in the top 3.

### What the agent can do
- **R3. Three ways to read.** It can list columns, get the measurements of a column, and search the policy. It also receives the findings of the run. It can't write its own queries, and nothing it receives holds a raw value.
- **R4. Restricted by the platform.** The agent uses the restricted identity. That identity is refused on Bronze, Silver, the vault and every Gold table except the review queue.
- **R5. Human decisions are safe.** The agent's identity can write to the review queue, but no agent run changes a status, a name or a note set by a person, and none deletes a row. This is enforced by code and proved by a test.
- **R6. Names are data.** A column name containing instructions can't give the agent new abilities or get past the checks in R9.

### What the agent writes
- **R7. Explanation and fix.** Each rule finding gets a cited explanation and a proposed fix, marked as written by AI. If the agent fails on a finding, the finding stays as the rules left it.
- **R8. It can add, not remove.** The agent can add a finding, marked as its own and `pending`. It can't close, change or hide what the rules found.
- **R9. Checked before saving.** A suggestion is rejected if it cites no LGPD article, cites a provision that wasn't retrieved in this run, uses measurements from another run, or names an unknown table or column. Rejections are counted.
- **R10. Safe reruns.** Running the agent again creates no duplicates.

### Limits
- **R11. Hard spending limit.** One run uses at most 200,000 tokens in and 20,000 out, and has a maximum number of steps. The limit is in code and is tested before the first real run. A run that reaches it stops and is recorded as incomplete.
- **R12. Rules-only still works.** Without Google settings, every existing command works and gives the same findings.

### Results
- **R13. Fair comparison.** Rules and agent are scored on the same audit. The agent runs three times, because its answers can vary, and every score is shown. The agent gets no hint about the planted cases, and its instructions aren't tuned to improve the score.
- **R14. Honest report.** The saved report lists hits, misses, false alarms, rejected suggestions, tokens used, and how often the cited article is the expected one. It is published whichever side wins.
- **R15. Documentation.** The README, architecture and code guide describe the agent, what it can write and its limits.
- **R16. Two languages.** Added by the owner on 2026-12-22. `README.en.md` and `README.pt.md` say the same thing in English and Brazilian Portuguese, and `README.md` links to both.

## Acceptance

`validation.md` will hold one check per requirement. The spec is done when:

- [ ] Every finding of the rules has a cited explanation and a proposed fix, or is listed as not explained.
- [ ] An invented citation, measurements from another run and an unknown table are all rejected.
- [ ] As the agent's identity, reading Bronze, Silver and the vault is refused.
- [ ] A decision set by hand is unchanged after an agent run.
- [ ] Rules-only gives the same seven findings with no Google settings.
- [ ] The report shows the rules and three agent runs side by side.

**Expected result:** the agent keeps the seven findings of the rules, because it can't remove them. P8 is uncertain: it and the decoy D3 have the same character shape (`A99.9`), and the agent never sees values. It may miss P8 or wrongly flag D3.

## Risks

- **The agent could change human decisions if our code has a bug,** because Databricks grants write access to a whole table and not to some columns. Its password would allow the same. R5 tests our code, not a stolen password.
- **ANPD's guidance and decisions can change.** Each excerpt has a date, and a sanction in another case proves nothing about a finding here.
- **A valid citation can still be irrelevant.** R9 can't catch that, so R14 measures it.
- **Google's budget only sends alerts.** R11 is the only thing that stops spending in this spec.
- **Eight planted problems are few.** One case moves recall by 12.5 points, so the comparison shows how the agent behaves, not how accurate it is.

## Decisions (owner, 2026-12-22)

1. **The agent writes directly to the review queue.** The reviewers will likely be the data team. The alternative was a separate table, where grants would protect human decisions. It is on the [roadmap](../roadmap.md) for later.
   - **Consequence:** a finished check of `deterministic_audit` proves that the restricted identity *can't* change the queue. This spec replaces it with the test in R5.
2. **The agent may try to catch P8,** with no hint and no new detector.
3. **It sees only** the measurements, the column inventory, the review queue and the policy text.
4. **Comparing runs over time** belongs to `routine_inspections`.
5. **The Google Cloud spend cap** is retried before `routine_inspections` starts.
6. **ANPD texts are included,** added after T7. They support an explanation but never replace the law. Court decisions are left out.
