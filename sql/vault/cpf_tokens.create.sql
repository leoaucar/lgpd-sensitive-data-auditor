CREATE TABLE vault.cpf_tokens (
  cpf_hash STRING,
  cpf STRING,
  is_synthetic BOOLEAN
)
COMMENT 'SYNTHETIC DATA ONLY. Links each CPF token to its CPF. Owner only.';
