-- Every column is text, so the data stays as received. Silver gives it types.
CREATE TABLE bronze.pessoas (
  id_pessoa STRING,
  id_familia STRING,
  cpf STRING,
  nis STRING,
  data_nasc STRING,
  sexo STRING,
  raca_cor STRING,
  deficiencia STRING,
  cep STRING,
  is_synthetic STRING,
  _source_file STRING
)
COMMENT 'SYNTHETIC DATA ONLY. Rows as received from the landing files.';

ALTER TABLE bronze.pessoas ALTER COLUMN id_pessoa SET TAGS ('lgpd_class' = 'pessoal');
ALTER TABLE bronze.pessoas ALTER COLUMN id_familia SET TAGS ('lgpd_class' = 'pessoal');
ALTER TABLE bronze.pessoas ALTER COLUMN cpf SET TAGS ('lgpd_class' = 'pessoal_identificador');
ALTER TABLE bronze.pessoas ALTER COLUMN nis SET TAGS ('lgpd_class' = 'pessoal_identificador');
ALTER TABLE bronze.pessoas ALTER COLUMN data_nasc SET TAGS ('lgpd_class' = 'quasi_identificador');
ALTER TABLE bronze.pessoas ALTER COLUMN sexo SET TAGS ('lgpd_class' = 'quasi_identificador');
ALTER TABLE bronze.pessoas ALTER COLUMN raca_cor SET TAGS ('lgpd_class' = 'sensivel');
ALTER TABLE bronze.pessoas ALTER COLUMN deficiencia SET TAGS ('lgpd_class' = 'sensivel');
ALTER TABLE bronze.pessoas ALTER COLUMN cep SET TAGS ('lgpd_class' = 'quasi_identificador');
