# Instructions for coding agents

LGPD Sensitive-Data Auditor: a learning and portfolio project. It inspects a lakehouse with synthetic data and writes cited findings to a human review queue.

## Read first

1. `specs/constitution.md`: the rules. They win over everything else in this repo.
2. `specs/tech-stack.md`: the tools, and why we chose them.
3. `specs/roadmap.md`: which specs are done and what comes next.
4. The folder of the spec you're working on.

## Spec-Driven Development

Each spec is a folder, `specs/YYYY-MM-DD-spec_name/` (date created, name in snake_case, never renamed):

- `spec.md`: what and why, with numbered requirements. No implementation detail.
- `plan.md`: how. Design, interfaces, data model, choices, risks.
- `tasks.md`: ordered tasks, each with the requirements it covers, a "done when" and its `REVIEW:` points.
- `validation.md`: a check for each requirement, how to run it, and the real result.

**Gates**
1. Draft `spec.md`, then stop for the owner's approval.
2. Draft `plan.md`, `tasks.md` and the checks in `validation.md`, then stop for approval.
3. Implement one task at a time.
4. Fill in the results in `validation.md`, then stop for acceptance.

**Status** is a line at the top of `spec.md`: `draft`, `approved`, `implementing` or `done`. Set `approved` or `done` only when the owner has said so.

- Planning work writes documents only. Implementation work covers only tasks in an approved spec.
- If the plan turns out to be wrong, stop and propose a change to the documents. Don't work around it in code.

## Learning mode

- For every significant choice, briefly explain why, the alternative and the trade-off.
- Mark code the owner must understand with `# REVIEW: <one-line reason>` (`-- REVIEW:` in SQL), and list those points at the end of each task.
- Prefer simple code over clever code. Don't hide logic in a framework.
- At the end of each day, write `docs/learning/dayN.md`: what was learned, and what to be able to explain in an interview.

## Safety

- Never read, request or use real personal data, even to make the synthetic data more realistic.
- Never print, log or commit raw values from data columns, or any secret. `.env` is git-ignored and never written by an agent.
- Never run the auditor against anything other than the synthetic demo catalog.
- Report failed checks as failed, with the output.

## Language

Code, docs and commits are in English, except `README.pt.md`. A change to `README.en.md` is made there too. Column names, LGPD text and synthetic data stay in Portuguese, and the AI agent writes its explanations and proposed fixes in Brazilian Portuguese.

## Commands

| Command | What it does |
|---|---|
| `uv sync` | Creates `.venv` with the locked packages |
| `uv run auditor generate --seed 42 --people 10000` | Writes the synthetic CSV files to `data/` |
| `uv run auditor load` | Fills every layer. `--source local` skips the bucket |
| `uv run auditor audit` | Measures Silver and Gold, and fills the review queue |
| `uv run auditor changes` | Shows what is new, open, reopened, resolved or not checked since the runs before |
| `uv run auditor evaluate` | Scores the latest audit and writes `eval/reports/day1.md` |
| `uv run auditor explain --runs 3` | Lets Gemini explain the latest audit, three times. Costs a few cents |
| `uv run auditor explain --missing` | The agent's weekly role: only findings with no explanation |
| `uv run auditor deploy` | Creates or updates the weekly job on Databricks. Ask the owner first |
| `uv run auditor inspect` | Starts that job as the restricted identity, and waits |
| `uv run auditor compare` | Scores the rules and the last three agent runs, and writes `eval/reports/day2.md` |
| `uv run auditor day1` | `generate`, `load`, `audit` and `evaluate` |
| `uv run auditor reset` | Drops the demo schemas, after typing the catalog name |
| `uv run pytest tests/unit` | Unit tests: no network, no credentials |
| `uv run pytest tests/integration` | Needs Databricks. Run `reset` first if another dataset is loaded |
| `uv run ruff check` | Lint |
| `uv run ruff format` | Format. CI runs it with `--check` |
| `uv run mypy` | Types |
| `uv run scripts/platform_check.py` | Tests the platforms. Needs `.env`, and leaves only the empty demo catalog |
