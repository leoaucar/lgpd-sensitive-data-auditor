INSERT OVERWRITE silver.familias BY NAME
SELECT
  id_familia,
  CAST(renda_per_capita AS DECIMAL(10, 2)) AS renda_per_capita,
  true AS is_synthetic
FROM bronze.familias;
