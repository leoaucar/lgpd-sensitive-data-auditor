-- Everything the tables need. Safe to run again.

CREATE SCHEMA IF NOT EXISTS bronze COMMENT 'SYNTHETIC DATA ONLY. Data as received, tagged and restricted.';
CREATE SCHEMA IF NOT EXISTS silver COMMENT 'SYNTHETIC DATA ONLY. Typed data with CPF tokens and masks.';
CREATE SCHEMA IF NOT EXISTS gold COMMENT 'SYNTHETIC DATA ONLY. Aggregates only.';
CREATE SCHEMA IF NOT EXISTS vault COMMENT 'SYNTHETIC DATA ONLY. Links CPF tokens to CPFs. Owner only.';
CREATE SCHEMA IF NOT EXISTS audit COMMENT 'SYNTHETIC DATA ONLY. Measurements and helper functions.';

CREATE VOLUME IF NOT EXISTS bronze.landing COMMENT 'SYNTHETIC DATA ONLY. CSV files waiting to be loaded.';

-- REVIEW: only the owner sees real values. The profiler must run as the owner, or it would
-- measure '***' and miss the problems hidden under a mask.
CREATE FUNCTION IF NOT EXISTS audit.mask_text(value STRING)
RETURNS STRING
COMMENT 'Shows the value to the owner and *** to everyone else.'
RETURN CASE WHEN session_user() = '{{owner_login}}' THEN value ELSE '***' END;

-- REVIEW: the restricted identity can read audit here, and the review queue in audit/tables.sql.
-- Access is refused unless it is granted, so Bronze, Silver, the vault and the other Gold tables
-- need no statement.
GRANT USE CATALOG ON CATALOG lgpd_demo_synthetic TO `{{restricted_id}}`;
GRANT USE SCHEMA ON SCHEMA audit TO `{{restricted_id}}`;
GRANT SELECT ON SCHEMA audit TO `{{restricted_id}}`;
