# Constitution

The rules every spec, plan and line of code in this project must follow. If a spec conflicts with this file, the spec changes, not the rule. Changing a rule takes its own pull request and the owner's approval.

## Purpose

An automated auditor that inspects a lakehouse, compares what it finds with a human-approved data contract and the LGPD, and writes cited findings to a review queue for a human (DPO or data steward).

## Process

1. **No code without an approved spec.** Planning and implementation are separate phases. If the code shows that the plan is wrong, stop, update the documents, get approval, then continue.

## Safety

2. **Detect and propose only.** The auditor never changes the audited data, its tags or its masks. Humans apply fixes.
3. **No raw personal values outside the data layers.** They never appear in profiles, logs, error messages, prompts, reports or GitHub Issues.
4. **Limits on the agent are enforced by grants and code, not by prompts.**
5. **Rules-only mode always works,** with no LLM and no LLM credentials.
6. **Synthetic data only.** It is never derived from real records and is labelled as synthetic everywhere it appears. No secrets in the repo. Cost stays near zero.

## Design

7. **The core is platform-independent.** Nothing outside `adapters/` imports platform code. Exceptions are named in the spec's `plan.md`.
8. **Every finding is traceable.** It cites the contract and a policy article.
9. **Reruns are safe.** No duplicates and no lost human decisions.
10. **Simple, readable code.** Significant choices are explained (why, alternative, trade-off). Misses are reported, not hidden.

## Quality

11. **Testing.**
    - Every requirement has at least one check in `validation.md`.
    - Unit tests need no network and no credentials.
    - A bug fix starts with a test that fails.
    - The safety tests are never skipped or weakened to make a build pass: no raw values, agent permissions, citation validation, synthetic data.
12. **Documentation.**
    - Docs change in the same pull request as the code.
    - Design choices go in the spec's `plan.md`, tools in `tech-stack.md`, results in `validation.md`.
    - Public functions have a short docstring.
    - The README's commands must work as written.
13. **Continuous integration.** Nothing reaches `main` without a pull request and passing checks. One branch per spec.

Rules for automated deployment and contract versioning will be added with their Phase 2 specs.
