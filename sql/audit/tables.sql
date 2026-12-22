-- What each run did and measured. Rows are only added, except that a run's end is filled in.

CREATE TABLE IF NOT EXISTS audit.runs (
  run_id STRING,
  git_sha STRING,
  mode STRING,
  status STRING,
  started_at TIMESTAMP,
  finished_at TIMESTAMP
)
COMMENT 'SYNTHETIC DATA ONLY. One row per run. A run that stays "running" stopped halfway.';

CREATE TABLE IF NOT EXISTS audit.column_inventory (
  run_id STRING,
  table_name STRING,
  column_name STRING,
  data_type STRING,
  tags MAP<STRING, STRING>,
  mask_name STRING
)
COMMENT 'SYNTHETIC DATA ONLY. Every column that existed, with its tags and mask.';

-- REVIEW: measurements is the JSON of a model that has no field for a raw value.
CREATE TABLE IF NOT EXISTS audit.profiles (
  profile_id STRING,
  run_id STRING,
  table_name STRING,
  column_name STRING COMMENT 'Empty in the row that describes the whole table.',
  measurements STRING
)
COMMENT 'SYNTHETIC DATA ONLY. Counts, lengths and character shapes. Never values.';

CREATE TABLE IF NOT EXISTS audit.table_coverage (
  run_id STRING,
  table_name STRING,
  checked BOOLEAN,
  error_class STRING
)
COMMENT 'SYNTHETIC DATA ONLY. Which tables were measured. One that was not is never "clean".';

-- REVIEW: the queue keeps only the first and last run of a finding. This table keeps every run, so
-- that "still open" and "came back" can be told apart. status_seen is a copy of the person's status
-- at that moment, which tells the auditor what the person had seen without writing to the queue.
CREATE TABLE IF NOT EXISTS audit.run_findings (
  run_id STRING,
  contract_id STRING,
  table_name STRING,
  column_name STRING,
  finding_type STRING,
  article_id STRING,
  kinds STRING COMMENT 'What the detectors recognized, such as cpf+phone. Never a value.',
  status_seen STRING COMMENT 'The status in the review queue when the run looked.'
)
COMMENT 'SYNTHETIC DATA ONLY. What each run found. The review queue holds the decisions.';

-- REVIEW: the last three columns belong to people. The auditor writes them once, as 'pending',
-- and never again.
CREATE TABLE IF NOT EXISTS gold.review_queue (
  contract_id STRING,
  table_name STRING,
  column_name STRING,
  finding_type STRING,
  contract_ref STRING,
  article_id STRING,
  profile_id STRING,
  inventory_run_id STRING,
  summary STRING,
  first_seen_run STRING,
  last_seen_run STRING,
  status STRING,
  decided_by STRING,
  decision_note STRING
)
COMMENT 'SYNTHETIC DATA ONLY. One row per problem, waiting for a human decision.';

-- The restricted identity can read the queue, and nothing else in Gold.
GRANT USE SCHEMA ON SCHEMA gold TO `{{restricted_id}}`;
GRANT SELECT ON TABLE gold.review_queue TO `{{restricted_id}}`;
