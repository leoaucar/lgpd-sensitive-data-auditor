# Plan: Agent enrichment

How we build what `spec.md` asks for. Requirement numbers (R1, R2...) refer to that file.

## Flow

```
latest finished audit ─► work list ─► one short conversation per item ─► checks ─► gold.review_queue
 (queue, inventory,       findings to       │        ▲                     │
  measurements)           explain +         ▼        │                     ├─► audit.agent_suggestions
                          columns to     Gemini ─► 3 read tools            └─► audit.agent_runs
                          look at                                                   │
eval/ground_truth.yaml ──────────────────────────────► comparison ◄─────────────────┘
                                                           ▼
                                                   eval/reports/day2.md
```

The agent runs on the owner's computer. It signs in to Databricks as the restricted identity and to Google with this project's own login. It never uses the owner's Databricks login.

## Code layout for this spec

```
src/auditor/
  agent/      policy.py  tools.py  checks.py  budget.py  loop.py  prompts.py
  core/       comparison.py   (models.py, ports.py and rules.py change)
  adapters/vertex/      llm.py
  adapters/databricks/  agent_store.py   (sink.py and lakehouse.py change)
policy/       lgpd.yaml  anpd_guide.yaml  anpd_decisions.yaml  internal_policy.yaml
eval/         policy_questions.yaml  reports/day2.md
sql/audit/    agent.sql
```

## Commands

| Command | What it does |
|---|---|
| `uv run auditor explain` | One agent run over the latest finished audit. `--runs 3` repeats it |
| `uv run auditor compare` | Scores the rules and the latest three complete agent runs, and writes `eval/reports/day2.md` |

`audit`, `evaluate` and `day1` don't call the agent and don't need Google (R12). The new tables and grants are created by `audit`, because only the owner can do that.

## What the agent works on

**Findings to explain (R7).** One conversation per finding of the rules: seven in the demo. The agent gets the finding's table, column, type and summary. It does **not** get the article that the rules cited. If it did, it could copy it, and measuring its citations (R14) would prove nothing.

**Columns to look at (R8).** One conversation per measured column that is missing from the contract and has no finding: three in the demo. This is the list the Day 1 report already asks a person to check. The agent can only report them as `undeclared`.
- **Why:** the other four finding types are exact comparisons with the contract, which the rules already do. The agent doesn't see the contract either (decision 3).
- **Alternative:** let it look at every column. It would flag declared columns, because it can't know that they are declared.
- **Trade-off:** a short list makes P8 easier to find. The three columns are P8, D2 and D3, so flagging all of them would score recall 8/8 with precision 8/10. The report shows this "flag everything" line next to the agent, so that a lucky guess isn't taken for skill.

**One short conversation each,** instead of one long one. Every call sends the whole conversation again, so short ones cost less, and a failure affects one item only. The trade-off is that the agent can't connect two findings.

## Tools (R3)

| Tool | Input | Returns |
|---|---|---|
| `list_columns` | table | Names, types, tags and mask names, from `audit.column_inventory` |
| `get_profile` | table, column | Counts, lengths and character shape, with their `profile_id` |
| `search_policy` | question in Portuguese | The three best provisions, with their IDs |
| `submit_explanation` or `submit_finding` | see below | `accepted`, or the reason for the rejection |

- Only the submit tool that fits the item is offered.
- The tools read from data loaded once at the start of the run, so an argument from the model never reaches a query. Only the latest audit is loaded.
- **Column names are untrusted (R6).** They are sent as JSON values, never as part of the instructions. An unknown tool, table or column gets an error, whatever the text says.
- **Why the inventory table:** Databricks hides some masks from identities without access to the table, so the agent could wrongly see "no mask".

## Policy and search (R1, R2)

- One YAML entry per provision: `id`, `text`, and `context` when it depends on an opening text. Each file has a `source`, a `kind` (`law`, `guidance`, `decision` or `internal`), and for public texts a `link` and the date `checked`. IDs follow the ones already in use, such as `LGPD-art11-II-b` and `LGPD-art13-par4`. ANPD ones look like `ANPD-guia-01` and `ANPD-caso-01`, and internal ones like `INT-03`.
- **ANPD:** a few hand-picked, word-for-word excerpts. Importing everything it publishes would fill the search with irrelevant text. Resolution 15/2024 (incident reports) is left out, because the official gazette refuses automated downloads, and art. 48 states the duty.
- The agent sees the `kind` of each result, and is told not to present another case's sanction as proof.
- The LGPD text is copied from the official site, in Portuguese, and the owner checks it. A unit test proves that every article cited by the rules and contracts has an entry.
- **Search:** BM25, written by us in about 40 lines. Text is lowercased, accents are removed and common words are dropped. It needs no package and always gives the same answer.
- The questions in `eval/policy_questions.yaml` are committed before the text or code they test.

## Checks before saving (R9)

`checks.py` returns a reason code or accepts:

| Reason | Rejected when |
|---|---|
| `citation_not_retrieved` | It cites an ID that `search_policy` didn't return in this conversation |
| `no_law_cited` | It cites no `LGPD-` provision |
| `wrong_evidence` | Its `profile_id` isn't the one from this audit for this column |
| `unknown_name` | The table or column isn't in this audit's inventory |
| `wrong_item` | It is about something other than the item it was given |
| `personal_number` | The text contains something shaped like a CPF or phone |
| `bad_format` | A field is missing, or a text is over its limit |

- "In this conversation" is stricter than the "in this run" of the spec, and simpler to check.
- `personal_number` is an extra check for rule 3 of the constitution. The agent never sees such numbers, but it could invent one.
- A `stale_declaration` has no measurement, so its evidence is the inventory run.
- The agent is told the reason and may try again within its step limit. Every rejection is counted. The rejected text isn't saved, only its reason.

## Limits (R11)

| Limit | Value |
|---|---|
| Tokens in, per run | 200,000 |
| Tokens out, per run, including the model's thinking | 20,000 |
| Tokens out, per call | 1,024 |
| Calls per conversation | 6 |

- **Before each call,** `budget.py` counts the tokens about to be sent and refuses the call if they don't fit. Counting is free. The per-call output limit shrinks to whatever is left.
- **After each call,** it records what Google reports as used. A failed call is charged at its maximum, because we can't know what it used.
- The SDK's own retries and automatic function calling are switched off. Otherwise calls would happen that the budget can't see.
- **When the limit is reached,** the run stops and is recorded as `incomplete`. What was already accepted is saved, and the rest is listed as not explained.
- **Estimate:** 10 conversations of about 3 calls and 2,500 tokens, so around 80,000 tokens in. This is a guess until the first run.
- **Confirmed in T8:** Google's count leaves out the tools' parameters, so the tools' full text is counted instead. This counts too much, never too little, for the tools.

## The model

- `gemini-3.5-flash-lite` on the `global` endpoint, which is where T0 tested it. `GEMINI_MODEL` in `.env` can change it. There is no automatic switch to the more expensive fallback.
- **Interface:** `ports.py` gets `LLMClient`, which starts a chat, and `LLMChat`, which counts the next request and sends it.
  - The adapter keeps the conversation itself, because Gemini adds signatures that must be sent back unchanged. The core never sees them.
  - Unit tests use a scripted fake, so they need no network.
- **Import rule:** `google.genai` joins the names that only `adapters/` may import. The existing exception for `scripts/platform_check.py` covers its Gemini check.
- **Settings:** the project and the bucket become separate requirements, so that `explain` doesn't ask for a bucket.

## Data model

New columns in `gold.review_queue`:

| Column | Meaning |
|---|---|
| `source` | `rules` or `agent` |
| `explanation`, `proposed_fix` | Written by AI, and labelled so in the column comments |
| `cited_chunks` | The provisions it cites |
| `ai_model`, `explained_run` | Which model and agent run wrote it |

New tables:

| Table | Columns |
|---|---|
| `audit.agent_runs` | agent_run_id, audit_run_id, git_sha, model, prompt_hash, status, tokens_in, tokens_out, calls, started_at, finished_at |
| `audit.agent_suggestions` | agent_run_id, contract_id, table_name, column_name, finding_type, kind, outcome, reason, cited_chunks |

- **Why a log as well as the queue:** the queue keeps only the latest explanation, but the comparison needs every run.
- **Existing queues are kept.** The missing columns are added to the table, and old rows get `source = 'rules'`. Nobody has to run `reset` or lose a decision.

### Saving (R5, R8, R10)
Two fixed `MERGE` statements, both without `DELETE`:
1. **Explanations:** update only the AI columns of a finding that exists. They never insert.
2. **Agent findings:** insert as `pending` with `source = 'agent'`. If the row exists and came from the agent, update its evidence and AI columns. If it came from the rules, do nothing.

Neither names `status`, `decided_by` or `decision_note`, except to set `pending` on a new row. The model never writes SQL.

### Changes to the rules' side (R12)
- The rules' `MERGE` also sets `source = 'rules'`. If the rules later find what the agent found first, the row becomes theirs.
- `evaluate` reads only rows with `source = 'rules'`. Otherwise the agent's findings would change the Day 1 score.

### Grants (R4, R5)

| Object | Restricted identity |
|---|---|
| `gold.review_queue` | read and write (new) |
| `audit.agent_runs`, `audit.agent_suggestions` | read and write (new) |
| The rest of `audit` | read, so it can't alter the evidence |
| `bronze`, `silver`, `vault`, the rest of `gold` | nothing |

## Comparison (R13, R14)

- Same audit, same ground truth, same scoring as Day 1. An agent run's findings are the rules' seven plus the ones it added.
- The report has one column for the rules, one per agent run, and one for "flag everything". It also lists rejections by reason, findings not explained, tokens, and cost.
- **Citation quality:** the share of explanations that cite at least one article the rules' map expects for that finding.
- **No tuning.** The prompt is developed with a made-up library contract and scripted answers, never with the demo. It is committed before the first run on the demo, and its hash is saved with each run. If it must change afterwards, for example because of a bug, `validation.md` records why and the earlier score stays.
- A unit test checks that the prompt names no planted column and doesn't mention health codes.

## Risks

- **Direct writes to the queue** depend on our code (decision 1 in the spec). Tests cover the code, not a stolen password.
- **The model may change its behaviour over time.** The report names the model, the prompt hash and the date. Google lists its retirement as July 21, 2027 or later.
- **20,000 tokens out may be tight,** because thinking counts. The run would end as `incomplete`, which is visible.
- **The search is weak on synonyms.** If a question fails, we improve the text handling, never the question.

## Decisions (owner, 2026-12-22)

1. **Explanations and proposed fixes are written in Brazilian Portuguese,** because the data team will read them. The rules' summaries, the code and the reports stay in English.
2. **The agent looks only at the columns missing from the contract,** and can only add `undeclared`.

## Sources (checked 2026-12-22)

- [Google Gen AI SDK](https://googleapis.github.io/python-genai/)
- [Gemini function calling](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/multimodal/function-calling)
- [Gemini token count](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/multimodal/get-token-count)
- [Gemini thinking](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/thinking)
- [Gemini model versions](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/learn/model-versions)
- [LGPD](https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13709.htm)
