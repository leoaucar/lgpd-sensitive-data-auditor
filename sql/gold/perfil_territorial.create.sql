-- Planted case P5: birth date, CEP and sex together point to single people.
CREATE TABLE gold.perfil_territorial (
  data_nasc DATE,
  cep STRING,
  sexo STRING,
  qtd_pessoas BIGINT,
  is_synthetic BOOLEAN
)
COMMENT 'SYNTHETIC DATA ONLY. People per birth date, CEP and sex.';
