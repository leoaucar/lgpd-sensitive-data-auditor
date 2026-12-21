# Spec: Data foundation

- **Status:** implementing
- **Created:** 2026-12-21
- **Day:** 1, tasks T0–T3 and T3b
- **Depends on:** nothing
- **Next spec:** `2026-12-21-deterministic_audit`

## Problem

An auditor can only be judged on data whose problems are already known. Real social-registry data can't be used. We need a realistic lakehouse with safe synthetic data, a contract that says what is allowed, and a known list of planted violations.

## Goal

From an empty workspace, build a labelled synthetic lakehouse (Bronze, Silver, Gold and a restricted vault), its data contract, and the list of right answers used to grade the auditor.

## In scope

- Checking what Databricks Free Edition really supports.
- Project skeleton, core models, contract loading and CI.
- Synthetic data, planted violations and ground truth.
- Loading from the landing bucket through to Gold, with access rules.

## Out of scope

- Finding the violations (next spec).
- Any LLM or agent.
- Scheduling and automated deployment.
- The contract versioning process (Phase 2).

## Requirements

### Platform
- **R1. Platform check first.** Each uncertain platform feature is tested before anything depends on it: restricted identity, secret storage, column masks, custom functions in SQL, and Gemini function calling. Each result is recorded, along with the fallback if one was needed.

### Synthetic data
- **R2. Repeatable.** The same seed and size always give identical files. Default size: about 10,000 people.
- **R3. Can't be real.**
  - The generator takes only a seed and a size. It reads no other data.
  - No generated CPF or NIS passes the official check-digit rule.
  - There are no names, emails or street addresses. Phones and CEPs use unassigned ranges.
  - Free text comes only from sentences written for this project.
- **R4. Clearly labelled.** The catalog, files, tables, README and a data notice all say that the data is synthetic.
- **R5. Not in the repo.** Generated data files are never committed.

### Tables
- **R6. Three datasets.**
  - `pessoas`: cpf, nis, data_nasc, sexo, raca_cor, deficiencia, cep
  - `familias`: renda_per_capita
  - `atendimentos`: free-text notes (`obs`)
  - Plus the linking keys and the planted columns in R11.

### Layers and access
- **R7. Bronze** holds the data as received, tagged and restricted. Loading the same files again adds no rows.
- **R8. Silver** replaces CPFs with tokens and masks sensitive attributes, except where a violation is planted. Reloading keeps the tags and masks that people have applied.
- **R9. Gold** holds aggregates only, with at least one compliant table where every group has 10 people or more.
- **R10. Restricted access.** Only the owner can read Bronze, Silver and the vault that links tokens to CPFs. A restricted identity is refused.

### Right answers
- **R11. Ground truth.** A file lists every planted case with its table, column and expected finding type.

| ID | Where | What's wrong | Expected finding |
|---|---|---|---|
| P1 | `silver.pessoas.deficiencia` | No tag or mask | `unprotected` |
| P2 | `silver.pessoas.cpf` | Raw CPF in Silver | `wrong_layer` |
| P3 | `silver.atendimentos.obs` | CPF and phone in free text | `undeclared` |
| P4 | `silver.pessoas.campo_07` | CPFs under a vague name | `undeclared` |
| P5 | `gold.perfil_territorial` | Tiny groups by birth date, CEP and sex | `too_identifiable` |
| P6 | `silver.pessoas.cpf_sha256` | Plain hash, reversible | `unprotected` |
| P7 | `silver.familias.telefone_contato` | In the contract, not in the table | `stale_declaration` |
| P8 | `silver.atendimentos.cod_ref` | Health codes (ICD-10) under a vague name | `undeclared` |
| D1 | `silver.pessoas.cpf_hash` | Nothing: keyed hash | none |
| D2 | `silver.atendimentos.protocolo` | Nothing: random 11-digit number | none |
| D3 | `silver.atendimentos.cod_equipamento` | Nothing: only looks like a health code | none |

### Contract
- **R12. Declares what is allowed.** For each column: classification, purpose, legal basis, allowed layers, protection per layer, and the Gold rule. CPF is classed as personal data, and race and disability as sensitive data (LGPD art. 5).
- **R13. More than one contract.** Contracts are one file per database, each with its own ID, platform and layer names. An invalid contract is rejected with a message naming the file and field.

### Project
- **R14. Portable core.** Code outside the adapters doesn't depend on Databricks or Google Cloud, except the uploader, whose only job is moving files between them.
- **R15. CI on every pull request.** It checks style, types, unit tests, contracts, the import rule, the synthetic-data rules and secrets. A failed check blocks the merge.
- **R16. Documented.** A README presents the project. A guide explains the architecture and every script, class and function, so that the owner can study and review them. Added by the owner during T3.

## Acceptance

`validation.md` will hold one check per requirement. The spec is done when:

- [ ] An empty workspace becomes a filled Gold layer by following the documented steps.
- [ ] Running those steps again changes no row counts and removes no tags or masks.
- [ ] The restricted identity is refused on Bronze, Silver and the vault, while the owner can read them.
- [ ] A test proves that no generated CPF or NIS is officially valid.
- [ ] Every planted case is really present in the data.

## Risks

- **Free Edition may not support a restricted identity.** Fallback: a second workspace user with limited access. R1 settles this first.
- **Using up the daily quota** stops all work for the day. Develop with a small sample and run full size only for validation.
- **The demo's CPFs are invalid on purpose,** which may confuse readers. The data notice explains why.

## Decisions (owner, 2026-12-21)

1. **Purposes and legal bases (R12)** are plausible examples, labelled as illustrative and not legal advice.
2. **P8 stays in the ground truth**, so the best expected Day 1 score is 7 of 8.
