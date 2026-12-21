# Tasks: Data foundation

Do them in order, one at a time. Each ends with its checks from `validation.md` and a list of its `REVIEW:` points.

## Before T0 (owner)

- [x] Create a Databricks Free Edition workspace.
- [x] Create a Google Cloud project with billing, a budget alert and a bucket in `us-central1`.
- [x] Run `gcloud auth application-default login`, with `CLOUDSDK_CONFIG` set to this project's own folder.
- [x] Fill in `.env`.
- [x] Run `gh auth refresh -h github.com -s workflow`, so CI files can be pushed (needed in T1).

## T0. Platform check

**Covers:** R1

- [x] Write `scripts/platform_check.py` with one function per check in `plan.md`.
- [x] Owner creates the restricted identity and puts its credentials in `.env`.
- [x] Run it, and record each result and any fallback in `validation.md`.
- [x] Update `tech-stack.md`: "to test" becomes "confirmed", or names the fallback.

**Done when:** every check has a recorded result, and each failure has a chosen fallback. If a fallback changes the design, stop and update `plan.md` first.

**REVIEW:**
- What the restricted identity can and can't do.

## T1. Skeleton, contract and CI

**Covers:** R12, R13, R14, R15

- [x] Set up `pyproject.toml` and `uv.lock`, and add the setup, test and lint commands to `AGENTS.md`.
- [x] Write the core models, the four interfaces and the contract loader.
- [x] Write `contracts/cadunico.yaml`, labelled as illustrative and not legal advice.
- [x] Add a second small contract in `tests/fixtures/contracts/`, with different layer names.
- [x] Write the import-rule test and the CI workflow.
- [x] Owner decides on making the repo public, then required checks are turned on for `main`.

**Done when:** both contracts load, a broken one is rejected by file and field name, and a test pull request that breaks the import rule fails CI.

**REVIEW:**
- Each column's classification, purpose and legal basis in the contract.
- `contains`: why expected identifiers are declared separately from the classification.

## T2. Synthetic data and ground truth

**Covers:** R2, R3, R4, R5, R6, R11

- [x] Write the CPF and NIS rules in `br_numbers.py`, with tests first.
- [x] Write the generator and its sentence templates.
- [x] Write `eval/ground_truth.yaml` with P1–P8 and D1–D3.
- [x] Write `DATA_NOTICE.md`.
- [x] Add the synthetic-data tests to CI.

**Done when:** two runs give identical files, and no generated 11-digit number passes the official CPF or NIS check.

**REVIEW:**
- Why the shifted check digits can never be valid.
- Why random 11-digit numbers need the same check.
- Proof that the generator reads no outside data.

## T3. Loading and access

**Covers:** R4, R7, R8, R9, R10

- [x] Write `sql_runner.py` with the catalog guard.
- [x] Write the uploader: bucket, then Volume.
- [x] Write the SQL for setup, Bronze, vault, Silver and Gold.
- [x] Apply starting tags, masks and grants.
- [x] Write `load` and `reset`.
- [x] Write the integration tests.

**Done when:** a second `load` changes no row counts, a tag and a mask added by hand survive it, and the restricted identity is refused on Bronze, Silver and the vault.

**REVIEW:**
- HMAC or plain hash, and where the key lives.
- Who the mask lets through, and why the profiler must be one of them.
- Why Silver tables are never recreated.

## T3b. Documentation

**Covers:** R16. Added by the owner on 2026-12-21.

- [x] Write `docs/architecture.md`: the design, the decisions and a study path.
- [x] Write `docs/code-guide.md`: every script, class and function.
- [x] Write `README.md`.
- [x] Write the test that finds undocumented code and broken links.

**Done when:** the test passes, and the README's commands work as written from a fresh clone.

**REVIEW:**
- The study path in `docs/architecture.md`: can you answer each question?

## Closing the spec

- [x] Run every check in `validation.md` at full size and record the real results.
- [x] Owner accepts, and the status becomes `done`.
