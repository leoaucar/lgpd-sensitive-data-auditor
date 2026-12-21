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
