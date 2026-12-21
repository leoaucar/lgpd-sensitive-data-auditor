INSERT OVERWRITE vault.cpf_tokens BY NAME
SELECT DISTINCT
  lower(hex(hmac(secret('{{secret_scope}}', '{{secret_key}}'), cpf))) AS cpf_hash,
  cpf,
  true AS is_synthetic
FROM bronze.pessoas;
