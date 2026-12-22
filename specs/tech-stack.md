# Tech stack

What we use, why, what else we considered, and the cost of the choice. Exact Python package versions are pinned in `uv.lock` once the code exists.

**Confirmed** means the official docs or a local check support it. **To test** means task T0 of `data_foundation` must confirm it before we build on it.

## Platforms

### Databricks Free Edition (lakehouse)
- **Why:** Unity Catalog gives tags, masks and grants to audit, at no cost.
- **Alternative:** BigQuery only. Simpler with GCP, but less relevant to Databricks roles.
- **Trade-off:** tight limits, listed below.
- **Confirmed limits:**
  - Serverless only, with one 2X-Small SQL warehouse and at most 5 concurrent job tasks.
  - Outbound internet limited to trusted domains, and no custom storage locations.
  - One workspace, with no account console or account-level APIs.
  - Going over quota shuts compute down for the day, or for the month in extreme cases.
  - Inactive accounts may be deleted, and commercial use is not allowed.
- **Confirmed by T0 (2026-12-21):** creating a catalog, service principal with OAuth secret, secret scope, column mask, custom SQL function, and `INSERT OVERWRITE` keeping tags and masks.

### Google Cloud (landing bucket and LLM)
- **Why:** GCS is a realistic landing zone, and Vertex AI supports keyless login from GitHub Actions.
- **Alternative:** upload straight to Databricks. Fewer steps, but no cloud-storage part to show.
- **Trade-off:** needs a billing account, even if usage stays near zero.
- **Region:** `us-central1`, one of the Always Free storage regions.

### GitHub Actions (CI and the weekly inspection)
- **Why:** free for public repos, and recruiters can see the runs.
- **Alternative:** Cloud Run + Cloud Scheduler (Phase 2).
- **Trade-off:** schedules are disabled after 60 days without repo activity, and runs can be delayed at busy times.

## Data layer

### SQL files for Bronze, Silver and Gold
- **Why:** readable, and they run on the one free warehouse.
- **Alternative:** PySpark notebooks.
- **Trade-off:** less Spark on display.

### `COPY INTO` for loading Bronze
- **Why:** plain SQL that skips files it has already loaded.
- **Alternative:** Auto Loader, better for many files or changing schemas.
- **Trade-off:** no streaming to show. The README will say when to switch.

### `INSERT OVERWRITE` into existing Silver tables
- **Why:** recreating a table could drop its tags and masks, undoing approved fixes.
- **Alternative:** `CREATE OR REPLACE TABLE`, which is shorter.
- **Trade-off:** schema changes need an explicit migration step.

### HMAC-SHA256 tokens for CPF
- **Why:** the same CPF always gives the same token, so joins work. Without the key, the token can't be reversed by trying every CPF.
- **Alternative:** random tokens. No key to leak, but every load must look up the vault.
- **Trade-off:** a leaked key makes every token reversible. The key lives in a Databricks secret scope.
- **How:** the built-in `hmac()` and `secret()` SQL functions, so no custom Python function is needed. **Confirmed by T0:** both work on the free warehouse, although `secret()` is still in preview in Databricks SQL.

## Python

### Python 3.12 and `uv`
- **Why:** `uv` handles the environment, lock file and commands in one tool. Both are installed (Python 3.12.7, uv 0.13.15).
- **Alternative:** pip + venv, or Poetry.
- **Trade-off:** less familiar to some readers. `uv run auditor day1` replaces `make day1`, because `make` isn't installed on this Windows machine.

### Pydantic (data models)
- **Why:** rejects wrong or missing fields when an object is created. This matters most for the agent's output.
- **Alternative:** dataclasses, which are in the standard library but don't validate.
- **Trade-off:** one more dependency.

### `Protocol` (interfaces)
- **Why:** adapters only need the right methods, with no base class to inherit from.
- **Alternative:** abstract base classes, which fail at runtime if a method is missing.
- **Trade-off:** Python doesn't check a `Protocol` at runtime, so we need `mypy`.

### Python's `random` (synthetic data)
- **Why:** a seeded `random.Random` gives repeatable values with no extra dependency.
- **Alternative:** Faker. Dropped in T2: its dates depend on the computer's timezone, and it makes CPFs with valid check digits, some of which could match a real person's number.
- **Trade-off:** we write the small helper functions ourselves.

### Client libraries
- `databricks-sdk` for uploads and SQL, `google-cloud-storage` for the bucket, `google-genai` for Gemini (Day 2).

## Quality tools

- **`pytest`:** tests.
- **`ruff`:** lint and format in one fast tool. Alternative: black + flake8 + isort.
- **`mypy`:** types, including whether adapters match their interfaces.
- **`gitleaks`:** looks for committed secrets.

## Agent (Day 2)

### Vertex AI Gemini, with the model ID in config
- **First choice:** `gemini-3.5-flash-lite`, $0.30 in / $2.50 out per 1M tokens. **Confirmed by T0:** function calling.
- **Fallback:** `gemini-3.8-flash`, whose docs confirm function calling. $1.50 / $7.50 from January 1, 2027.
- **Cap per run:** 200k tokens in, 20k out. At most about $0.11 or $0.45.
- **Measured in spec 3:** about 41,000 tokens in and 3,200 out per run, so about $0.02 for ten items. Its token count leaves out the tools' parameters, so we count their text ourselves.
- **Alternative:** an AI Studio key. Faster to set up, but it's a long-lived secret.

### Plain function-calling loop
- **Why:** every step is visible.
- **Alternative:** LangGraph or Google ADK.
- **Trade-off:** we write the retry and stop logic ourselves.

### BM25 keyword search over the policy text
- **Why:** small corpus, repeatable results, no vector database.
- **Alternative:** embeddings.
- **Trade-off:** weaker on synonyms.

### Databricks Asset Bundle for the job
- **Why:** the job definition is versioned as YAML.
- **Alternative:** create the job through the SDK.
- **Trade-off:** needs the Databricks CLI (1.32.0) and its own login.
- **Confirmed by T10 (2026-12-22):** a wheel task runs on the Free Edition as the owner, and an identity with `CAN MANAGE RUN` can start it but not change it.

### `hatchling` (build tool)
- **Why:** it can put the contracts, policy and SQL inside the wheel, which the job needs because it has no repo.
- **Alternative:** `uv_build`, used until then. Simpler, but it only packs `src/`.
- **Trade-off:** one small build script, which also writes the commit into the wheel.

### Workload Identity Federation (Google login from GitHub)
- **Why:** no stored key. Google accepts only one workflow, on `main` of one repo.
- **Alternative:** a service account key as a GitHub secret. Easier, but it works from anywhere until someone revokes it.
- **Trade-off:** more setup. **Confirmed by T10:** Gemini accepts this login directly, with one permission.

## Not in the MVP

Automated deployment, Terraform (documented but not applied), Airflow, Postgres and BigQuery adapters, Cloud Run.

## Sources (checked 2026-12-21)

- [Databricks Free Edition limits](https://docs.databricks.com/aws/en/getting-started/free-edition-limitations)
- [Databricks `hmac` function](https://docs.databricks.com/aws/en/sql/language-manual/functions/hmac)
- [Databricks `secret` function](https://docs.databricks.com/aws/en/sql/language-manual/functions/secret)
- [Databricks service principal OAuth](https://docs.databricks.com/aws/en/dev-tools/auth/oauth-m2m)
- [Gemini model versions](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/learn/model-versions)
- [Vertex AI pricing](https://cloud.google.com/vertex-ai/generative-ai/pricing)
- [Google auth action](https://github.com/google-github-actions/auth)
- [GitHub Actions schedules](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)
