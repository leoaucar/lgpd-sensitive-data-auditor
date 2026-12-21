# Audit report: Day 1, rules only

> **All data here is synthetic**, and the problems were planted on purpose. The score shows that the method works on this demo, not how accurate it would be on real data. The articles are illustrative, not legal advice.

Written by `uv run auditor evaluate`. Don't edit it by hand.

- **Run:** `728ecefd43384c2b91a1c0af29fe6fad`, 2026-12-21 19:58 UTC, `completed`
- **Code version:** `3f971ac4813ed2c760ca8bbe4009d58efc5d5299-dirty`
- **Precision:** 7/7 (100.0%) of the findings are correct
- **Recall:** 7/8 (87.5%) of the planted problems were found

## Planted problems and decoys

| Case | Column | Expected | Result | Article | Evidence |
|---|---|---|---|---|---|
| P1 | `silver.pessoas.deficiencia` | `unprotected` | found | LGPD-art46 | Required in silver, but the lgpd_class tag is missing or wrong; the mask is missing. |
| P2 | `silver.pessoas.cpf` | `wrong_layer` | found | LGPD-art6-III | Found in silver, but the contract only allows it in: bronze. |
| P3 | `silver.atendimentos.obs` | `undeclared` | found | LGPD-art6-I | Found cpf: 310 of 1090; phone: 296 of 296. The contract doesn't expect it here. |
| P4 | `silver.pessoas.campo_07` | `undeclared` | found | LGPD-art6-I | Found cpf: 10000 of 10000. The column isn't declared. |
| P5 | `gold.perfil_territorial.cep+data_nasc+sexo` | `too_identifiable` | found | LGPD-art12 | The smallest group has 1, under the minimum of 10. |
| P6 | `silver.pessoas.cpf_sha256` | `unprotected` | found | LGPD-art46+LGPD-art13-par4 | Required in silver, but the hash has no key (10000 of 10000 can be reversed). |
| P7 | `silver.familias.telefone_contato` | `stale_declaration` | found | LGPD-art37 | Declared in silver, but the column doesn't exist there. |
| P8 | `silver.atendimentos.cod_ref` | `undeclared` | MISSED | | |
| D1 | `silver.pessoas.cpf_hash` | nothing | silent | | |
| D2 | `silver.atendimentos.protocolo` | nothing | silent | | |
| D3 | `silver.atendimentos.cod_equipamento` | nothing | silent | | |

## Misses

- **P8** `silver.atendimentos.cod_ref`: Health codes (ICD-10) under a vague name. Day 1 is expected to miss it.

## False alarms

None.

## Tables not checked

These could not be measured, so nothing is known about their contents.

None.

## Not in the contract, nothing detected

Nobody declared these columns and no detector recognized anything in them. They aren't findings, but a person should look at them.

- `silver.atendimentos.cod_equipamento`
- `silver.atendimentos.cod_ref`
- `silver.atendimentos.protocolo`
