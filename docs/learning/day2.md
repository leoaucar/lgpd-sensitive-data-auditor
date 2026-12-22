# Day 2: what was learned

Two specs were built: `agent_enrichment` (an AI agent that explains findings) and `routine_inspections` (a weekly run that compares audits and tells people).

## The main ideas

**An agent is a loop.** The model asks for a tool, our code runs it and sends back the answer, until something is accepted or a limit is reached. Everything that makes it safe is in our code, not in the prompt.

**Put the limits where the model can't argue with them.** The platform decides what the agent can read, fixed tools decide what it can do, and code checks what it wrote.

**Measure the agent against something simple.** Reporting every undeclared column finds P8 without thinking. The agent had to beat that, and as a detector it didn't. That result decided its weekly role: it writes, and doesn't look for problems.

**A citation that exists can still be wrong.** The code proves that the agent looked an article up. Only 1 or 2 of its 7 texts per run cited an article that the rules' map expects.

**"Gone" and "not seen" are different.** A finding is resolved only if someone looked and it wasn't there. A table that couldn't be measured says nothing.

**A decision covers what the person saw.** "Rejected, it only holds phones" is no answer once CPFs appear in the same column.

**Whoever starts a job shouldn't be able to change it.** The audit needs the owner's access. GitHub only needs to say "start". Keeping the two apart makes a stolen secret much less useful.

## Surprises

- Google's token count leaves out the tools' parameters: 112 counted, 417 used. We count their text ourselves.
- Google accepted a limit of 1 token a day and didn't enforce it. A limit that wasn't tested isn't a limit.
- Databricks lets whoever starts a job pass parameters, even if the job has none. Ours refuses to run.
- A run's `creator_user_name` in Databricks is the owner of the job, not who started it.
- The first real comparison said that an older run had "0 findings". Its findings had never been saved, so the honest answer was "not recorded".
- A new Google permission was refused at first and worked about 90 seconds later.

## Be able to explain in an interview

1. **Why write the agent loop by hand instead of using a framework?**
   It is about 20 lines, every step is visible, and a scripted model can test it. The cost is writing the limits and the error handling ourselves.
2. **What stops a hostile column name from giving the agent orders?**
   The model may believe it, but it has no tool that could obey. The tools only read what is already in memory, and the one that writes is checked.
3. **How is spending limited?**
   Before each call, the code counts the tokens and refuses a call that doesn't fit. A spend cap at Google is the second layer, for the case that our code is wrong.
4. **Why does the agent use its own identity?**
   Its limits then come from Databricks and not from a prompt. It is refused on every table with data.
5. **How does the auditor know what a person had seen when they decided?**
   Each audit saves the status next to what it found. The first one with a new status dates the decision to the audit before it.
6. **Why does one unchecked week not reopen every finding?**
   Each run is compared with the last one that checked the table, not simply the last one.
7. **How does GitHub reach Google without a key?**
   GitHub signs a statement of which repo, branch and workflow is running. Google checks it against a rule and gives a login that lasts minutes.
8. **How do you make sure that one run opens one issue?**
   A hidden marker in the body. Findings are marked by audit and failures by workflow run, because repeating a workflow makes a new audit.
9. **What is the weakest point now?**
   The restricted identity can write to the whole review queue, decisions included. A separate table for the agent's texts would let Databricks protect them.
