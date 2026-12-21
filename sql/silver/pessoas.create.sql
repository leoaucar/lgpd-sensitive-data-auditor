-- Holds planted cases P1, P2, P4 and P6 on purpose. See eval/ground_truth.yaml.
CREATE TABLE silver.pessoas (
  id_pessoa STRING,
  id_familia STRING,
  cpf STRING,
  cpf_hash STRING,
  cpf_sha256 STRING,
  campo_07 STRING,
  data_nasc DATE,
  sexo STRING,
  raca_cor STRING MASK audit.mask_text,
  deficiencia STRING,
  cep STRING,
  is_synthetic BOOLEAN
)
COMMENT 'SYNTHETIC DATA ONLY. One row per person.';

ALTER TABLE silver.pessoas ALTER COLUMN id_pessoa SET TAGS ('lgpd_class' = 'pessoal');
ALTER TABLE silver.pessoas ALTER COLUMN id_familia SET TAGS ('lgpd_class' = 'pessoal');
ALTER TABLE silver.pessoas ALTER COLUMN cpf_hash SET TAGS ('lgpd_class' = 'pessoal_pseudonimizado');
ALTER TABLE silver.pessoas ALTER COLUMN cpf_sha256 SET TAGS ('lgpd_class' = 'pessoal_pseudonimizado');
ALTER TABLE silver.pessoas ALTER COLUMN data_nasc SET TAGS ('lgpd_class' = 'quasi_identificador');
ALTER TABLE silver.pessoas ALTER COLUMN sexo SET TAGS ('lgpd_class' = 'quasi_identificador');
ALTER TABLE silver.pessoas ALTER COLUMN raca_cor SET TAGS ('lgpd_class' = 'sensivel');
ALTER TABLE silver.pessoas ALTER COLUMN cep SET TAGS ('lgpd_class' = 'quasi_identificador');
