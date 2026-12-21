-- Holds planted cases P3 and P8 and decoys D2 and D3. See eval/ground_truth.yaml.
CREATE TABLE silver.atendimentos (
  id_atendimento STRING,
  id_pessoa STRING,
  data_atendimento DATE,
  obs STRING MASK audit.mask_text,
  cod_ref STRING,
  cod_equipamento STRING,
  protocolo STRING,
  is_synthetic BOOLEAN
)
COMMENT 'SYNTHETIC DATA ONLY. One row per visit.';

ALTER TABLE silver.atendimentos ALTER COLUMN id_atendimento SET TAGS ('lgpd_class' = 'pessoal');
ALTER TABLE silver.atendimentos ALTER COLUMN id_pessoa SET TAGS ('lgpd_class' = 'pessoal');
ALTER TABLE silver.atendimentos ALTER COLUMN data_atendimento SET TAGS ('lgpd_class' = 'pessoal');
ALTER TABLE silver.atendimentos ALTER COLUMN obs SET TAGS ('lgpd_class' = 'sensivel');
