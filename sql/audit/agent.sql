-- What the AI agent did, and what its identity may write. Safe to run again.

CREATE TABLE IF NOT EXISTS audit.agent_runs (
  agent_run_id STRING,
  audit_run_id STRING,
  git_sha STRING,
  model STRING,
  prompt_hash STRING,
  status STRING,
  tokens_in INT,
  tokens_out INT,
  calls INT,
  started_at TIMESTAMP,
  finished_at TIMESTAMP
)
COMMENT 'SYNTHETIC DATA ONLY. One row per agent run. "incomplete" means that something was cut short.';

CREATE TABLE IF NOT EXISTS audit.agent_suggestions (
  agent_run_id STRING,
  contract_id STRING,
  table_name STRING,
  column_name STRING,
  finding_type STRING,
  kind STRING,
  outcome STRING,
  reason STRING,
  evidence_id STRING,
  cited_chunks STRING
)
COMMENT 'SYNTHETIC DATA ONLY. How each item ended. The text of a rejected suggestion is not kept.';

-- REVIEW: Databricks grants a whole table, not some columns. In the queue, only our code keeps the
-- agent away from the human columns. The owner accepted this on 2026-12-22. The rest of audit stays
-- read-only for this identity, so it can't change the evidence.
GRANT MODIFY ON TABLE gold.review_queue TO `{{restricted_id}}`;
GRANT MODIFY ON TABLE audit.agent_runs TO `{{restricted_id}}`;
GRANT MODIFY ON TABLE audit.agent_suggestions TO `{{restricted_id}}`;
