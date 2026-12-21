CREATE TABLE gold.resumo_faixa_etaria (
  faixa_etaria STRING,
  sexo STRING,
  qtd_pessoas BIGINT,
  is_synthetic BOOLEAN
)
COMMENT 'SYNTHETIC DATA ONLY. People per age band and sex, in groups of 10 or more.';
