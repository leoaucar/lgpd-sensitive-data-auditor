# Review questions

Every `REVIEW:` point in the code, as a question. Try to answer before you read the answer, then open the link to see where the code does it. The newest part comes first.

A test checks that no point is missing from this page, and that each link still leads to its line.

## The weekly inspection (spec 4)

1. **Which change makes a decision out of date?**<br>
    Another kind of data, such as CPFs in a column that only had phones. A different count of the same kind isn't a change, or almost every audit would ask the person again.<br>
    Code: [`history.py`, line 72](../../src/auditor/core/history.py#L72)
2. **Why is a finding still "there" when its table couldn't be checked?**<br>
    Nobody looked, so nothing can be claimed. If it counted as gone, the next good audit would call it "reopened", which is false.<br>
    Code: [`history.py`, line 197](../../src/auditor/core/history.py#L197)
3. **How does the auditor know what the person saw?**<br>
    The queue has no date for a decision, and the auditor may not write to the person's columns. So each audit copies the status. The first audit with a new status shows that the person had seen the one before it.<br>
    Code: [`history.py`, line 214](../../src/auditor/core/history.py#L214)
4. **Why a new table, if the queue already has every finding?**<br>
    The queue keeps only the first and last audit of a finding. That can't tell "open all along" from "fixed and came back".<br>
    Code: [`tables.sql`, line 41](../../sql/audit/tables.sql#L41)
5. **Why does a rejected finding that comes back open no issue?**<br>
    A person already said that it isn't a problem. It still appears in every list, and it does open an issue if its data changed.<br>
    Code: [`notice.py`, line 46](../../src/auditor/core/notice.py#L46)
6. **Why are failures marked by workflow and findings by audit?**<br>
    Repeating a workflow makes a new audit but keeps the workflow's ID. Marked by audit, a repeated failure would open a second issue. Marked by workflow, a first failure would hide what the second try found.<br>
    Code: [`notice.py`, line 73](../../src/auditor/core/notice.py#L73)
7. **Could a stranger stop an issue from opening?**<br>
    They could copy the hidden marker into their own issue. But the search only looks at issues with our label, and only people with access to the repo can add labels.<br>
    Code: [`issues.py`, line 31](../../src/auditor/adapters/github/issues.py#L31)
8. **Why is the job started without parameters?**<br>
    It has none. The next two answers show why that matters.<br>
    Code: [`job.py`, line 31](../../src/auditor/adapters/databricks/job.py#L31)
9. **What could go wrong if the job accepted parameters?**<br>
    Databricks lets whoever starts a job pass some. The job runs as the owner, so the restricted identity could change what the owner's access is used for. Any parameter stops it.<br>
    Code: [`job.py`, line 11](../../src/auditor/job.py#L11)
10. **Why keep two IDs in the secret area if they aren't secret?**<br>
    The audit gives read access to the restricted identity by its ID. Whoever starts the job must not be able to choose that ID, and only the owner can write to the secret area.<br>
    Code: [`job.py`, line 54](../../src/auditor/adapters/databricks/job.py#L54)
11. **Who does the job run as, and who decides that?**<br>
    The person who deployed it. `CAN_MANAGE_RUN` lets the restricted identity start and cancel a run, but not edit the job, its identity or its permissions.<br>
    Code: [`databricks.yml`, line 29](../../databricks.yml#L29)
12. **Why must this workflow never run on a pull request?**<br>
    Anyone can open one in a public repo. Their code would run next to the Databricks secret and the Google login.<br>
    Code: [`inspection.yml`, line 3](../../.github/workflows/inspection.yml#L3)
13. **Why accept one kind of Google login file and refuse the others?**<br>
    GitHub's file holds no key, only a way to exchange a token that expires in minutes. A stored key would keep working after a leak, even if it belongs to this project.<br>
    Code: [`config.py`, line 66](../../src/auditor/config.py#L66)
14. **Why does `auditor changes` use the restricted identity?**<br>
    It only reads the audit tables and the queue, so it needs nothing more. The less a login can do, the less a mistake can break.<br>
    Code: [`cli.py`, line 155](../../src/auditor/cli.py#L155)
15. **What does the weekly agent cost when nothing is new?**<br>
    Nothing. It stops before it creates a client for the model.<br>
    Code: [`cli.py`, line 368](../../src/auditor/cli.py#L368)
16. **Why compare nothing after a failed audit?**<br>
    The latest finished audit would be last week's. Showing it as this week's result would hide the failure.<br>
    Code: [`cli.py`, line 422](../../src/auditor/cli.py#L422)

## The AI agent (spec 3)

17. **What is an agent, in this project?**<br>
    This loop: the model asks for tools, our code runs them and sends the answers back, until something is accepted, the model stops asking or a limit is reached.<br>
    Code: [`loop.py`, line 18](../../src/auditor/agent/loop.py#L18)
18. **Why check the budget before a call and not after?**<br>
    After the call, the money is already spent. Before it, a call that doesn't fit is never made.<br>
    Code: [`budget.py`, line 27](../../src/auditor/agent/budget.py#L27)
19. **When is a citation accepted?**<br>
    Only if the policy search returned it in the same conversation. An ID that the model remembers or invents is refused. This proves that it was looked up, not that it fits.<br>
    Code: [`checks.py`, line 89](../../src/auditor/agent/checks.py#L89)
20. **Why are the names that the model sends not trusted?**<br>
    A column name could hold instructions that the model followed. So every name is looked up in what was already read, and nothing is built from it.<br>
    Code: [`tools.py`, line 82](../../src/auditor/agent/tools.py#L82)
21. **Why may the prompt not hint at the planted problems?**<br>
    The score would then measure the hint. The prompt was fixed before the first real run and has a hash that shows any change.<br>
    Code: [`prompts.py`, line 9](../../src/auditor/agent/prompts.py#L9)
22. **Why isn't the agent told which article the rules cited?**<br>
    It could copy it, and its citations would look better than they are.<br>
    Code: [`prompts.py`, line 56](../../src/auditor/agent/prompts.py#L56)
23. **Why do the texts have different weights as sources?**<br>
    A law binds everyone. Guidance explains it, and a decision is about one case. The agent must always cite at least one article of the law.<br>
    Code: [`policy.py`, line 38](../../src/auditor/agent/policy.py#L38)
24. **Why does the search turn plurals into singulars?**<br>
    The law writes "dados anonimizados" and a person asks about "um dado anonimizado". Only exact words match, so without this it would find nothing in common. Both sides are changed the same way, so an odd result does no harm.<br>
    Code: [`policy.py`, line 67](../../src/auditor/agent/policy.py#L67)
25. **How does BM25 rank a text?**<br>
    A rare word counts more than a common one, repeating a word helps less each time, and long texts get no advantage for being long. A synonym finds nothing.<br>
    Code: [`policy.py`, line 99](../../src/auditor/agent/policy.py#L99)
26. **Why turn off the automatic retries of Google's library?**<br>
    Each retry could cost money without our budget seeing it.<br>
    Code: [`llm.py`, line 19](../../src/auditor/adapters/vertex/llm.py#L19)
27. **Why not trust Google's token count?**<br>
    It leaves out the tools' parameters: it said 112 for a call that used 417. The tools are counted as plain text, which gives more than they really use. For a limit, too much is the safe side.<br>
    Code: [`llm.py`, line 60](../../src/auditor/adapters/vertex/llm.py#L60)
28. **Why catch every kind of error here?**<br>
    One that got through would skip the budget, and its message could repeat what was sent. So only the kind of error is kept.<br>
    Code: [`llm.py`, line 126](../../src/auditor/adapters/vertex/llm.py#L126)
29. **What exactly can the agent change in the queue?**<br>
    These two statements: one fills in the AI columns, the other adds its own findings as `pending`. Neither deletes, and neither touches a status, a name or a note.<br>
    Code: [`agent_store.py`, line 32](../../src/auditor/adapters/databricks/agent_store.py#L32)
30. **What protects human decisions from the agent's identity?**<br>
    Only our code. Databricks gives access to a whole table, not to some columns. This is the weakest point of the design, and the owner accepted it on 2026-12-22.<br>
    Code: [`agent.sql`, line 32](../../sql/audit/agent.sql#L32)
31. **Why is the owner's login never used to run the agent?**<br>
    With it, the agent could reach everything. With its own identity, Databricks refuses the tables with data.<br>
    Code: [`cli.py`, line 347](../../src/auditor/cli.py#L347)
32. **Can the project switch to a more expensive model by itself?**<br>
    No. Only one setting chooses the model, and a failure never triggers another one.<br>
    Code: [`config.py`, line 58](../../src/auditor/config.py#L58)
33. **Why compare the agent with "flag everything"?**<br>
    Reporting every undeclared column finds P8 with no judgment. The agent is only worth its cost as a detector if it beats that.<br>
    Code: [`comparison.py`, line 67](../../src/auditor/core/comparison.py#L67)

## Measuring and judging (spec 2)

34. **Why isn't one valid CPF enough to flag a column?**<br>
    About 1 in 100 random 11-digit numbers passes the check. So the detector asks how many match, with limits that were fixed before the code existed.<br>
    Code: [`detectors.py`, line 15](../../src/auditor/core/detectors.py#L15)
35. **How is a raw value kept out of the measurements?**<br>
    There is no field to put it in, and unknown fields are errors.<br>
    Code: [`models.py`, line 55](../../src/auditor/core/models.py#L55)
36. **And in the saved measurements?**<br>
    The column holds the JSON of that same model, so the same rule applies.<br>
    Code: [`tables.sql`, line 23](../../sql/audit/tables.sql#L23)
37. **Why does the CPF check exist in SQL and in Python?**<br>
    Values must be checked inside Databricks, and the Python version is the readable one. A test runs the same cases through both.<br>
    Code: [`functions.sql`, line 5](../../sql/audit/functions.sql#L5)
38. **Can the shape of a value reveal the value?**<br>
    No. Every letter becomes A and every digit becomes 9, in any alphabet. Only punctuation and length remain.<br>
    Code: [`functions.sql`, line 62](../../sql/audit/functions.sql#L62)
39. **How can a hostile column name not change a query?**<br>
    Names can't be sent as parameters, so each is quoted, with every backtick doubled. It must also be in the inventory.<br>
    Code: [`metadata.py`, line 14](../../src/auditor/adapters/databricks/metadata.py#L14)
40. **Why hide the message of a validation error?**<br>
    It quotes what it refused, which could be a value from the data.<br>
    Code: [`profiler.py`, line 92](../../src/auditor/adapters/databricks/profiler.py#L92)
41. **What happens to people with a missing CEP when groups are counted?**<br>
    They form a group of their own. Leaving them out could hide the smallest group.<br>
    Code: [`profiler.py`, line 122](../../src/auditor/adapters/databricks/profiler.py#L122)
42. **Why does "wrong layer" win over "unprotected"?**<br>
    The column has to leave that layer. Asking for a mask there too would report one problem twice.<br>
    Code: [`rules.py`, line 122](../../src/auditor/core/rules.py#L122)
43. **What is the difference between precision and recall?**<br>
    Precision: when it speaks, is it right? Recall: how much of what exists does it find? One is easy to raise by lowering the other.<br>
    Code: [`evaluation.py`, line 58](../../src/auditor/core/evaluation.py#L58)
44. **What may a new audit change in the queue?**<br>
    Only the evidence. The person's columns aren't in the statement, there is no delete, and it is one statement, so it saves everything or nothing.<br>
    Code: [`sink.py`, line 19](../../src/auditor/adapters/databricks/sink.py#L19)
45. **Who do the last three columns of the queue belong to?**<br>
    To people. The auditor writes `pending` once, when it adds the row, and never again.<br>
    Code: [`tables.sql`, line 56](../../sql/audit/tables.sql#L56)
46. **What is left behind if an audit stops halfway?**<br>
    The evidence is saved first and the queue last. So the queue is unchanged, and the run stays marked as `running`.<br>
    Code: [`cli.py`, line 251](../../src/auditor/cli.py#L251)
47. **What happens when one table fails?**<br>
    The others continue. That table is recorded as not checked, and never taken for clean.<br>
    Code: [`cli.py`, line 475](../../src/auditor/cli.py#L475)

## The lakehouse and its contract (spec 1)

48. **What stops the auditor from running on another database?**<br>
    This check. Any catalog other than the synthetic demo is refused before a connection is used.<br>
    Code: [`sql_runner.py`, line 52](../../src/auditor/adapters/databricks/sql_runner.py#L52)
49. **Why throw away the original database error?**<br>
    Databricks can quote the value that caused it. Only the error class is kept, and the original is also removed from the traceback.<br>
    Code: [`sql_runner.py`, line 70](../../src/auditor/adapters/databricks/sql_runner.py#L70)
50. **Why are tags and masks set only when a table is created?**<br>
    Setting them on every load would undo what a person has fixed since.<br>
    Code: [`lakehouse.py`, line 147](../../src/auditor/adapters/databricks/lakehouse.py#L147)
51. **What would a new HMAC key break?**<br>
    Every token would change, so old and new data could no longer be joined. That is why an existing key is never replaced.<br>
    Code: [`lakehouse.py`, line 184](../../src/auditor/adapters/databricks/lakehouse.py#L184)
52. **Why `INSERT OVERWRITE` and not a new table?**<br>
    It replaces the rows and keeps the table, with its tags and masks.<br>
    Code: [`pessoas.load.sql`, line 1](../../sql/silver/pessoas.load.sql#L1)
53. **Why a keyed token and not a plain hash?**<br>
    There are few enough CPFs to hash them all and compare. With a secret key that attack fails, and the same CPF still gives the same token.<br>
    Code: [`pessoas.load.sql`, line 9](../../sql/silver/pessoas.load.sql#L9)
54. **Why must the profiler run as the owner?**<br>
    Anyone else sees `***`. It would measure the mask and miss a CPF hidden under it.<br>
    Code: [`setup.sql`, line 11](../../sql/setup/setup.sql#L11)
55. **Where is it written that the restricted identity can't read Bronze?**<br>
    Nowhere. Databricks refuses everything that wasn't granted, so only what it can read is listed.<br>
    Code: [`setup.sql`, line 18](../../sql/setup/setup.sql#L18)
56. **Why does `.env` win over the shell?**<br>
    The computer may have a work login set in the shell. This project must never use it by accident.<br>
    Code: [`config.py`, line 42](../../src/auditor/config.py#L42)
57. **Why can no CPF in the demo belong to a real person?**<br>
    The first 9 digits allow only one pair of check digits. Adding 1 to each always gives a wrong pair.<br>
    Code: [`br_numbers.py`, line 15](../../src/auditor/core/br_numbers.py#L15)
58. **Why check random numbers that aren't meant to be CPFs?**<br>
    About 1 in 100 would be a valid CPF by chance, and more would be a valid NIS. Either could be someone's, so such a number is drawn again.<br>
    Code: [`generate.py`, line 187](../../src/auditor/datagen/generate.py#L187)
59. **Why are `classification` and `contains` separate?**<br>
    One says how sensitive a column is, the other which identifiers may be in it. That is how a CPF inside an already sensitive notes field is still caught.<br>
    Code: [`contract.py`, line 39](../../src/auditor/core/contract.py#L39)
60. **Who decides which columns can identify someone together?**<br>
    Only the contract. A column that it classifies wrongly is left out of the group check.<br>
    Code: [`contract.py`, line 110](../../src/auditor/core/contract.py#L110)
61. **What should a person review in the contract?**<br>
    The classification, purpose and legal basis of each column. The whole audit rests on them, and here they are only plausible examples.<br>
    Code: [`cadunico.yaml`, line 6](../../contracts/cadunico.yaml#L6)

## The policy texts

62. **What happens if a word of the law is copied wrongly?**<br>
    It becomes a wrong quote in the review queue. The official text always wins.<br>
    Code: [`lgpd.yaml`, line 8](../../policy/lgpd.yaml#L8)
63. **Why is citing art. 13, paragraph 4 open to question?**<br>
    It defines pseudonymization for public health studies. Using it for a plain hash is an analogy.<br>
    Code: [`rule_article_map.yaml`, line 5](../../policy/rule_article_map.yaml#L5)
64. **Is ANPD's guide a rule?**<br>
    No. It explains how ANPD reads the law, but isn't binding by itself.<br>
    Code: [`anpd_guide.yaml`, line 4](../../policy/anpd_guide.yaml#L4)
65. **What does one sanction case prove?**<br>
    Only how the inspectors saw that case. It isn't a rule for others.<br>
    Code: [`anpd_decisions.yaml`, line 3](../../policy/anpd_decisions.yaml#L3)
66. **What must the invented internal policy never do?**<br>
    Hint at a planted problem. It only repeats what the contract already requires.<br>
    Code: [`internal_policy.yaml`, line 4](../../policy/internal_policy.yaml#L4)

## The first platform check

67. **Why does `.env` win here too?**<br>
    For the same reason as in the settings: a work login must not be used by accident.<br>
    Code: [`platform_check.py`, line 82](../../scripts/platform_check.py#L82)
68. **Why don't the restricted identity's settings use Databricks' usual names?**<br>
    The library reads those names by itself, and could sign the owner in as the restricted identity without saying so.<br>
    Code: [`platform_check.py`, line 109](../../scripts/platform_check.py#L109)
69. **How can a secret key be tested without showing it?**<br>
    It is used inside SQL and only the token comes back. The key never appears in the query or its history.<br>
    Code: [`platform_check.py`, line 182](../../scripts/platform_check.py#L182)
70. **When does a refusal prove that access control works?**<br>
    Only when it is a permission error. A stopped warehouse or a missing table also fails, and proves nothing.<br>
    Code: [`platform_check.py`, line 268](../../scripts/platform_check.py#L268)
