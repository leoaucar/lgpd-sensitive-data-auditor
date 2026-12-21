-- REVIEW: INSERT OVERWRITE replaces the rows and keeps the table, so tags and masks that people
-- have applied survive. CREATE OR REPLACE TABLE could drop them.
INSERT OVERWRITE silver.pessoas BY NAME
SELECT
  id_pessoa,
  id_familia,
  -- P2: the raw CPF should have stayed in Bronze.
  cpf,
  -- REVIEW: with the key, the same CPF always gives the same token. Without it, nobody can
  -- find the CPF by trying every number.
  lower(hex(hmac(secret('{{secret_scope}}', '{{secret_key}}'), cpf))) AS cpf_hash,
  -- P6: with no key, hashing every possible CPF reveals which one this is.
  sha2(cpf, 256) AS cpf_sha256,
  -- P4: CPFs under a name that says nothing.
  cpf AS campo_07,
  CAST(data_nasc AS DATE) AS data_nasc,
  sexo,
  raca_cor,
  deficiencia,
  cep,
  true AS is_synthetic
FROM bronze.pessoas;
