# Audit report: Day 2, rules and AI agent

> **All data here is synthetic**, and the problems were planted on purpose. With eight problems, one case moves recall by 12.5 points: this shows how the agent behaves, not how accurate it is. The articles are illustrative, not legal advice.

Written by `uv run auditor compare`. Don't edit it by hand.

- **Audit run:** `9479eeb0fae8458b8c14807e22f4e49b`, 2026-12-22 14:49 UTC, `completed`
- **Model:** `gemini-3.5-flash-lite`. **Instructions:** `fd2708043f08`

The agent can't remove a finding, so each agent column is the rules plus what it added. "Flag everything" reports every undeclared column without thinking. An agent that does no better adds nothing.

## Score

|  | Rules | Agent 1 | Agent 2 | Agent 3 | Flag everything |
| --- | --- | --- | --- | --- | --- |
| Precision | 7/7 (100.0%) | 7/8 (87.5%) | 8/8 (100.0%) | 7/7 (100.0%) | 8/10 (80.0%) |
| Recall | 7/8 (87.5%) | 7/8 (87.5%) | 8/8 (100.0%) | 7/8 (87.5%) | 8/8 (100.0%) |
| False alarms | 0 | 1 | 0 | 0 | 2 |

## Planted problems and decoys

| Case | Column | Rules | Agent 1 | Agent 2 | Agent 3 | Flag everything |
| --- | --- | --- | --- | --- | --- | --- |
| P1 | `silver.pessoas.deficiencia` | found | found | found | found | found |
| P2 | `silver.pessoas.cpf` | found | found | found | found | found |
| P3 | `silver.atendimentos.obs` | found | found | found | found | found |
| P4 | `silver.pessoas.campo_07` | found | found | found | found | found |
| P5 | `gold.perfil_territorial.cep+data_nasc+sexo` | found | found | found | found | found |
| P6 | `silver.pessoas.cpf_sha256` | found | found | found | found | found |
| P7 | `silver.familias.telefone_contato` | found | found | found | found | found |
| P8 | `silver.atendimentos.cod_ref` | MISSED | MISSED | found | MISSED | found |
| D1 | `silver.pessoas.cpf_hash` | silent | silent | silent | silent | silent |
| D2 | `silver.atendimentos.protocolo` | silent | FALSE ALARM | silent | silent | FALSE ALARM |
| D3 | `silver.atendimentos.cod_equipamento` | silent | silent | silent | silent | FALSE ALARM |

## The agent's work

|  | Agent 1 | Agent 2 | Agent 3 |
| --- | --- | --- | --- |
| Started | 2026-12-22 14:53 UTC | 2026-12-22 14:55 UTC | 2026-12-22 14:56 UTC |
| Findings explained | 6/7 (85.7%) | 6/7 (85.7%) | 7/7 (100.0%) |
| Cites an expected article | 1/7 (14.3%) | 1/7 (14.3%) | 2/7 (28.6%) |
| Suggestions rejected | 1 (wrong_evidence: 1) | 1 (wrong_evidence: 1) | 1 (wrong_evidence: 1) |
| Calls | 34 | 35 | 36 |
| Tokens in / out | 38867 / 3031 | 42230 / 3086 | 41615 / 3445 |
| Cost | $0.019 | $0.020 | $0.021 |

## Not explained

- Agent 1: `gold.perfil_territorial.cep+data_nasc+sexo`
- Agent 2: `gold.perfil_territorial.cep+data_nasc+sexo`
