"""Compares the rules with several runs of the agent, on the same audit."""

from collections import Counter
from dataclasses import dataclass

from auditor.core.contract import Contract
from auditor.core.evaluation import (
    Case,
    GroundTruth,
    RunRecord,
    Score,
    bullets,
    ratio,
    score,
    short,
    table_of,
)
from auditor.core.models import FindingType, SuggestionRecord
from auditor.core.rules import ArticleMap, reported_by_agent, undeclared_columns

RUNS = 3
# US dollars per million tokens, in and out. See specs/tech-stack.md.
PRICES = {"gemini-3.5-flash-lite": (0.30, 2.50), "gemini-3.8-flash": (1.50, 7.50)}


class NotComparable(Exception):
    """There aren't enough complete runs with the same model and instructions."""


@dataclass(frozen=True)
class AgentRun:
    """What one complete run of the agent did."""

    agent_run_id: str
    model: str
    prompt_hash: str
    tokens_in: int
    tokens_out: int
    calls: int
    started_at: str
    records: list[SuggestionRecord]

    def ended(self, kind: str, outcome: str) -> list[SuggestionRecord]:
        """Return the records of one kind of item with one outcome."""
        return [r for r in self.records if (r.kind, r.outcome) == (kind, outcome)]


def latest_runs(runs: list[AgentRun]) -> list[AgentRun]:
    """Return the last three runs, if they used the same model and instructions."""
    chosen = runs[-RUNS:]
    if len(chosen) < RUNS or len({(run.model, run.prompt_hash) for run in chosen}) > 1:
        raise NotComparable(
            f"The latest audit needs {RUNS} complete agent runs with the same model and "
            f"instructions. Run `auditor explain --runs {RUNS}` first."
        )
    return chosen


def with_agent(
    truth: GroundTruth, contract: Contract, audit: RunRecord, added: list[SuggestionRecord]
) -> Score:
    """Score the findings of the rules plus the ones the agent added."""
    extra = [reported_by_agent(contract, record) for record in added]
    return score(truth, contract, [*audit.findings, *extra])


# REVIEW: reporting every undeclared column finds P8 without any judgment. The agent is only worth
# something if it does better than this.
def flag_everything(contract: Contract, audit: RunRecord) -> list[SuggestionRecord]:
    """Pretend to be an agent that reports every column it was asked to look at."""
    return [
        SuggestionRecord(
            contract_id=contract.contract_id,
            table=column.table,
            column=column.name,
            finding_type=FindingType.UNDECLARED,
            kind="look",
            outcome="accepted",
            evidence_id="none",
            citations=["LGPD-none"],
        )
        for column in undeclared_columns(contract, audit.columns, audit.findings)
        if column.table.full_name not in audit.not_checked
    ]


def citation_quality(audit: RunRecord, articles: ArticleMap, run: AgentRun) -> str:
    """Count the accepted texts that cite at least one article that the rules' map expects."""
    expected = {
        (finding.table, finding.column, finding.finding_type): set(finding.article_id.split("+"))
        for finding in audit.findings
    }
    accepted = [*run.ended("explain", "accepted"), *run.ended("look", "accepted")]
    default = set(articles.undeclared.articles)
    right = [
        r
        for r in accepted
        if expected.get((r.table, r.column, r.finding_type), default) & set(r.citations)
    ]
    return ratio(len(right), len(accepted))


def render_comparison(
    truth: GroundTruth,
    contract: Contract,
    articles: ArticleMap,
    audit: RunRecord,
    runs: list[AgentRun],
) -> str:
    """Write the comparison as Markdown. It holds names, counts and article IDs, never values."""
    names = ["Rules", *(f"Agent {n}" for n in range(1, len(runs) + 1)), "Flag everything"]
    added = [run.ended("look", "accepted") for run in runs]
    options = [[], *added, flag_everything(contract, audit)]
    scores = [with_agent(truth, contract, audit, option) for option in options]
    to_explain = len(audit.findings)
    lines = [
        "# Audit report: Day 2, rules and AI agent",
        "",
        "> **All data here is synthetic**, and the problems were planted on purpose. With eight "
        "problems, one case moves recall by 12.5 points: this shows how the agent behaves, not how "
        "accurate it is. The articles are illustrative, not legal advice.",
        "",
        "Written by `uv run auditor compare`. Don't edit it by hand.",
        "",
        f"- **Audit run:** `{audit.run_id}`, {audit.started_at}, `{audit.status}`",
        f"- **Model:** `{runs[0].model}`. **Instructions:** `{runs[0].prompt_hash}`",
        "",
        "The agent can't remove a finding, so each agent column is the rules plus what it added. "
        '"Flag everything" reports every undeclared column without thinking. An agent that does no '
        "better adds nothing.",
        "",
        "## Score",
        "",
        _row(["", *names]),
        _row(["---"] * (len(names) + 1)),
        _row(["Precision", *(result.precision for result in scores)]),
        _row(["Recall", *(result.recall for result in scores)]),
        _row(["False alarms", *(str(len(result.false_alarms)) for result in scores)]),
        "",
        "## Planted problems and decoys",
        "",
        _row(["Case", "Column", *names]),
        _row(["---"] * (len(names) + 2)),
        *(_case_row(case, contract, scores) for case in truth.cases),
        "",
        "## The agent's work",
        "",
        _row(["", *names[1:-1]]),
        _row(["---"] * (len(runs) + 1)),
        _row(["Started", *(run.started_at for run in runs)]),
        _row(
            [
                "Findings explained",
                *(ratio(len(run.ended("explain", "accepted")), to_explain) for run in runs),
            ]
        ),
        _row(["Cites an expected article", *(citation_quality(audit, articles, r) for r in runs)]),
        _row(["Suggestions rejected", *(_rejections(run) for run in runs)]),
        _row(["Calls", *(str(run.calls) for run in runs)]),
        _row(["Tokens in / out", *(f"{run.tokens_in} / {run.tokens_out}" for run in runs)]),
        _row(["Cost", *(_cost(run) for run in runs)]),
        "",
        "## Not explained",
        "",
        *bullets(
            f"Agent {n}: `{short(record.table)}.{record.column}`"
            for n, run in enumerate(runs, start=1)
            for record in run.ended("explain", "nothing")
        ),
        "",
    ]
    return "\n".join(lines)


def _row(cells: list[str]) -> str:
    """Make one row of a table."""
    return f"| {' | '.join(cells)} |"


def _case_row(case: Case, contract: Contract, scores: list[Score]) -> str:
    """Show how each option did on one case."""
    place = (table_of(case, contract), case.column)
    cells = []
    for result in scores:
        if case.expected_finding is None:
            flagged = place in [(f.table, f.column) for f in result.false_alarms]
            cells.append("FALSE ALARM" if flagged else "silent")
        else:
            cells.append("found" if case.id in result.correct else "MISSED")
    return _row([case.id, f"`{case.layer}.{case.table}.{case.column}`", *cells])


def _rejections(run: AgentRun) -> str:
    """Count the rejected suggestions, by reason."""
    reasons = Counter(record.reason for record in run.records if record.outcome == "rejected")
    listed = ", ".join(f"{name}: {times}" for name, times in sorted(reasons.items()))
    return f"{reasons.total()} ({listed})" if reasons else "0"


def _cost(run: AgentRun) -> str:
    """Estimate the price of a run from the tokens it used."""
    if run.model not in PRICES:
        return "unknown price"
    price_in, price_out = PRICES[run.model]
    return f"${(run.tokens_in * price_in + run.tokens_out * price_out) / 1_000_000:.3f}"
