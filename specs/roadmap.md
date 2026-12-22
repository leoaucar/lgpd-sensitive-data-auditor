# Roadmap

The four specs of the MVP, in order, and what comes after them. Each `spec.md` holds the real requirements and wins over this page. The requirements of a spec that isn't approved yet are drafts.

| # | Spec | Tasks | Status |
|---|---|---|---|
| 1 | [`data_foundation`](2026-12-21-data_foundation/spec.md) | T0–T3b | done, 2026-12-21 |
| 2 | [`deterministic_audit`](2026-12-21-deterministic_audit/spec.md) | T4–T6 | done, 2026-12-21 |
| 3 | [`agent_enrichment`](2026-12-22-agent_enrichment/spec.md) | T7–T9 | implementing |
| 4 | `routine_inspections` | T10–T12 | not written yet |

## Done

### 1. Data foundation
A synthetic lakehouse (Bronze, Silver, Gold and a vault), its data contract, the planted problems used for grading, access rules, CI and documentation. All 24 checks pass.

### 2. Deterministic audit
Measurements without raw values, five finding types, the review queue and a score, with no AI. All 22 checks pass. Precision 7/7 and recall 7/8: P8, the health codes in `cod_ref`, is the known miss.

## Next

### 3. Agent enrichment
An AI agent explains each finding, cites the policy and proposes a fix. In short:

- A policy text to cite, and a search over it.
- Three read tools, no raw values and no free SQL.
- Every suggestion is checked before it is saved.
- Hard limits on tokens and steps.
- A side-by-side comparison with the rules, over three agent runs.

The numbered requirements are in its [`spec.md`](2026-12-22-agent_enrichment/spec.md).

### 4. Routine inspections
A weekly run that shows what changed. It is written after spec 3 is validated, because the results may change it.

**Before starting (owner)**
- [ ] Retry the Google Cloud spend cap. Today's budget only sends alerts, and a weekly run spends without anyone watching.

**Draft requirements**
- **R1. Run comparison.** Each finding is new, open (with its age), resolved or reopened.
- **R2. "Not checked" is never "resolved".** A finding is resolved only if its table was checked in that run.
- **R3. Human decisions survive** every change of state.
- **R4. Exposure before and after.** A few counts show whether things improved between runs.
- **R5. Weekly, with no browser login.** GitHub Actions is the only scheduler. It starts a Databricks job that runs as the owner. The agent's identity may start that job but not edit it.
- **R6. Few secrets.** The Google login is keyless and limited to this repo. Databricks needs one stored secret, for the restricted identity only.
- **R7. One GitHub Issue per run with new findings.** It is labelled synthetic, holds no raw values, and a rerun doesn't duplicate it.
- **R8. Visible failures.** A run that stops or has gaps never looks clean.
- **R9. Documentation.** README v2, a short `README.pt-BR.md` and the Day 2 learning notes.

**Acceptance:** two runs, with one manual fix and one new violation between them, show new, open and resolved findings.

**Main risk:** `auditor audit` signs in through a browser and runs on the owner's computer. The first task tests whether it can run as a Databricks job.

**If time runs short, cut in this order:** exposure counts, reopened findings, the Portuguese README. Never cut the permission tests or the citation checks.

## After spec 4

### 5. Review and enrichment of the ANPD guidelines
Spec 3 adds only a few ANPD excerpts. This spec reviews them and adds what is missing. It is written after spec 4.

**Starting points**
- Check that each excerpt still matches ANPD's current version, and use ANPD's own copy of the public-sector guide.
- Read Resolution 15/2024 (incident reports), which couldn't be downloaded automatically, and decide what to include.
- Read more sanction cases about public bodies, and the outcome of the appeal in the Pernambuco case.
- Follow ANPD's work on anonymization and on minimum security standards. Both were still in progress on 2026-12-21.
- Decide how often the texts are checked again, and by whom.
- Add new search questions before each new text.

## Later (Phase 2)

Each gets its own spec.

- **A separate table for the agent's suggestions,** so that Databricks grants, and not only our code, protect human decisions. Worth doing before any use outside this demo.
- A separate identity for measuring, that can read but not write.
- Scanning Bronze.
- Automated deployment, and a process for changing contracts.
- Postgres and BigQuery adapters.
- Airflow, and Cloud Run with Cloud Scheduler.
