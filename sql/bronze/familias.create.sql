-- Every column is text, so the data stays as received. Silver gives it types.
CREATE TABLE bronze.familias (
  id_familia STRING,
  renda_per_capita STRING,
  is_synthetic STRING,
  _source_file STRING
)
COMMENT 'SYNTHETIC DATA ONLY. Rows as received from the landing files.';

ALTER TABLE bronze.familias ALTER COLUMN id_familia SET TAGS ('lgpd_class' = 'pessoal');
ALTER TABLE bronze.familias ALTER COLUMN renda_per_capita SET TAGS ('lgpd_class' = 'pessoal');
