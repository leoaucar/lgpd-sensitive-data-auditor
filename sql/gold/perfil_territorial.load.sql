INSERT OVERWRITE gold.perfil_territorial BY NAME
SELECT
  data_nasc,
  cep,
  sexo,
  count(*) AS qtd_pessoas,
  true AS is_synthetic
FROM silver.pessoas
GROUP BY data_nasc, cep, sexo;
