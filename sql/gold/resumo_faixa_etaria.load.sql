-- Ages are counted on a fixed date, so the result never depends on today.
INSERT OVERWRITE gold.resumo_faixa_etaria BY NAME
WITH idades AS (
  SELECT sexo, floor(months_between(DATE'2026-01-01', data_nasc) / 12) AS idade
  FROM silver.pessoas
)
SELECT
  CASE
    WHEN idade < 12 THEN '00-11'
    WHEN idade < 18 THEN '12-17'
    WHEN idade < 30 THEN '18-29'
    WHEN idade < 60 THEN '30-59'
    ELSE '60+'
  END AS faixa_etaria,
  sexo,
  count(*) AS qtd_pessoas,
  true AS is_synthetic
FROM idades
GROUP BY ALL
-- A smaller group could point to a person, so it is left out.
HAVING count(*) >= 10;
