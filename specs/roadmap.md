# Roadmap

The four specs of the MVP, in order, and what comes after them. Each `spec.md` holds the real requirements and wins over this page. The requirements of a spec that isn't approved yet are drafts.

| # | Spec | Tasks | Status |
|---|---|---|---|
| 1 | [`data_foundation`](2026-12-21-data_foundation/spec.md) | T0–T3b | done, 2026-12-21 |
| 2 | [`deterministic_audit`](2026-12-21-deterministic_audit/spec.md) | T4–T6 | done, 2026-12-21 |
| 3 | [`agent_enrichment`](2026-12-22-agent_enrichment/spec.md) | T7–T9 | done, 2026-12-22 |
| 4 | [`routine_inspections`](2026-12-22-routine_inspections/spec.md) | T10–T12 | done, 2026-12-22 |

## Done

### 1. Data foundation
A synthetic lakehouse (Bronze, Silver, Gold and a vault), its data contract, the planted problems used for grading, access rules, CI and documentation. All 24 checks pass.

### 2. Deterministic audit
Measurements without raw values, five finding types, the review queue and a score, with no AI. All 22 checks pass. Precision 7/7 and recall 7/8: P8, the health codes in `cod_ref`, is the known miss.

### 3. Agent enrichment
An AI agent that explains each finding, cites the policy and proposes a fix, with checks and spending limits in code. All 27 checks pass. In three runs it reported P8 once, for the wrong reason, and raised one false alarm. It is useful for drafting text, not for finding problems.

### 4. Routine inspections
A weekly run, every Monday, that shows what is new, open, reopened, resolved or not checked, and opens a GitHub issue only when someone is needed. The audit runs as a Databricks job, and GitHub starts it with an identity that can't change it. All 26 checks have passed. A failing Databricks job was tested only in unit tests, not on GitHub.

## Next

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
