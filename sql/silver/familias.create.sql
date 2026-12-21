-- P7: the contract also declares telefone_contato, which is missing here on purpose.
CREATE TABLE silver.familias (
  id_familia STRING,
  renda_per_capita DECIMAL(10, 2),
  is_synthetic BOOLEAN
)
COMMENT 'SYNTHETIC DATA ONLY. One row per family.';

ALTER TABLE silver.familias ALTER COLUMN id_familia SET TAGS ('lgpd_class' = 'pessoal');
ALTER TABLE silver.familias ALTER COLUMN renda_per_capita SET TAGS ('lgpd_class' = 'pessoal');
