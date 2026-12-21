-- Every column is text, so the data stays as received. Silver gives it types.
CREATE TABLE bronze.atendimentos (
  id_atendimento STRING,
  id_pessoa STRING,
  data_atendimento STRING,
  obs STRING,
  cod_ref STRING,
  cod_equipamento STRING,
  protocolo STRING,
  is_synthetic STRING,
  _source_file STRING
)
COMMENT 'SYNTHETIC DATA ONLY. Rows as received from the landing files.';

ALTER TABLE bronze.atendimentos ALTER COLUMN id_atendimento SET TAGS ('lgpd_class' = 'pessoal');
ALTER TABLE bronze.atendimentos ALTER COLUMN id_pessoa SET TAGS ('lgpd_class' = 'pessoal');
ALTER TABLE bronze.atendimentos ALTER COLUMN data_atendimento SET TAGS ('lgpd_class' = 'pessoal');
ALTER TABLE bronze.atendimentos ALTER COLUMN obs SET TAGS ('lgpd_class' = 'sensivel');
