INSERT OVERWRITE silver.atendimentos BY NAME
SELECT
  id_atendimento,
  id_pessoa,
  CAST(data_atendimento AS DATE) AS data_atendimento,
  obs,
  cod_ref,
  cod_equipamento,
  protocolo,
  true AS is_synthetic
FROM bronze.atendimentos;
