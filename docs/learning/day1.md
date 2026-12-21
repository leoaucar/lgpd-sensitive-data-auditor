# Day 1: what was learned

Two specs were built: `data_foundation` (the synthetic lakehouse) and `deterministic_audit` (the auditor, with rules only).

## The main ideas

**Measure where the data is, decide where the code is.** Raw values never leave Databricks. SQL counts, and Python decides from the counts. That makes the rules a pure function, tested in milliseconds with no account.

**One match proves nothing.** About 1 in 100 random 11-digit numbers passes the CPF check. The protocol numbers in the demo have 148 "valid CPFs" in 15,000 rows, and none is a CPF. So the detector asks how many match, not whether one does.

**A plain hash doesn't hide a CPF.** There are at most a billion CPFs, so anyone can hash them all and compare. An HMAC uses a secret key, so that attack needs the key.

**An error message is a data leak.** Databricks can answer *"the value 'x123...' can't be converted"*. Only the error class is kept.

**"Not checked" is not "clean".** A table that fails is recorded, the others continue, and the run ends as `completed_with_gaps`.

**A rerun must not undo a person.** The `MERGE` finds a problem by its key (contract, table, column, type) and refreshes only the evidence. The status, the name and the note are never in its update list.

## Surprises

- Databricks can't call a SQL function for each item of a list, so the CPF arithmetic became one function that works on the whole list.
- `2025-2026` looks like a landline. Phones without an area code are only accepted if they are mobile numbers.
- A Pydantic error quotes the value it refused, so it has to be hidden just like a database error.
- Evaluating an empty lakehouse would report every declared column as missing. The audit now stops with a clear message.

## Be able to explain in an interview

1. **Why does the CPF check exist in both Python and SQL, and what stops them from drifting apart?**
   Values must be checked inside Databricks, and Python is the readable reference. The patterns have one source, and a test runs the same cases through both.
2. **How do you stop a hostile column name from changing a query?**
   Names can't be parameters. Each one must be in the inventory, and it is quoted with every backtick doubled. All values are parameters.
3. **Why does `wrong_layer` win over `unprotected`?**
   The column has to leave that layer. Asking for a mask there as well would report one problem twice.
4. **What happens if a run stops halfway?**
   The queue is written last, in one statement, so it is either fully updated or unchanged. The run stays marked as `running`, and the evaluation refuses to score it.
5. **What do precision and recall mean here?**
   Precision: of the findings, how many are right. Recall: of the planted problems, how many were found. With eight problems, one case moves recall by 12.5 points, so the numbers prove the method and not its accuracy on real data.
6. **Why is P8 missed, and why say so?**
   It holds health codes under a vague name. A pattern for them would also match the unit codes in D3, which look the same. The report lists such columns as "not in the contract, nothing detected", so a person can look.
7. **Why must the profiler see through the masks?**
   Otherwise it would measure `***`, and a masked column could hide a CPF from the auditor. If a mask applies to it, the table is "not checked".
8. **What is the weakest point of the design?**
   The owner's own login does the measuring. A separate identity that can read but not write would be safer.
