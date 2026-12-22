"""One run of the agent: what to work on, and one conversation for each item."""

from dataclasses import dataclass, field

from auditor.agent.budget import Budget, LimitReached, ask
from auditor.agent.checks import Item, Reason, Snapshot, Suggestion
from auditor.agent.policy import PolicySearch
from auditor.agent.prompts import INSTRUCTIONS, question
from auditor.agent.tools import Toolbox
from auditor.core.contract import Contract
from auditor.core.models import Finding, FindingType, SuggestionRecord, ToolResult
from auditor.core.ports import LLMClient, LLMFailed
from auditor.core.rules import undeclared_columns

MAX_CALLS = 6


# REVIEW: this is the whole agent. The model asks for tools, the code runs them and sends the
# answers back, until something is accepted, the model stops asking or a limit is reached.
def converse(
    client: LLMClient, instructions: str, first_message: str, toolbox: Toolbox, budget: Budget
) -> None:
    """Hold one conversation. What was accepted and rejected is left in the toolbox.

    Raises LimitReached when the run's budget is used up, and LLMFailed when a call fails.
    """
    chat = client.start_chat(instructions, toolbox.specs)
    message: str | list[ToolResult] = first_message
    for _ in range(MAX_CALLS):
        step = ask(chat, message, budget)
        results = []
        for call in step.calls:
            results.append(toolbox.run(call))
            if toolbox.accepted:
                return
        if not results:
            return
        message = results


@dataclass(frozen=True)
class Worked:
    """How one item ended."""

    item: Item
    accepted: Suggestion | None = None
    rejections: list[Reason] = field(default_factory=list)
    # Why it was cut short, or empty.
    problem: str = ""

    def records(self) -> list[SuggestionRecord]:
        """Describe each rejection, then how the item ended."""
        base = SuggestionRecord(
            contract_id=self.item.contract_id,
            table=self.item.table,
            column=self.item.column,
            finding_type=self.item.finding_type,
            kind=self.item.kind,
            outcome="failed" if self.problem else "nothing",
            reason=self.problem,
        )
        if self.accepted:
            end = {
                "outcome": "accepted",
                "evidence_id": self.accepted.evidence_id,
                "citations": self.accepted.citations,
            }
            base = base.model_copy(update=end)
        rejected = [
            base.model_copy(
                update={
                    "outcome": "rejected",
                    "reason": r.value,
                    "evidence_id": "",
                    "citations": [],
                }
            )
            for r in self.rejections
        ]
        return [*rejected, base]


def list_items(
    contracts: dict[str, Contract], findings: list[Finding], snapshot: Snapshot
) -> list[Item]:
    """List the findings to explain, then the measured columns that nobody declared."""
    items = [
        Item(
            kind="explain",
            contract_id=finding.contract_id,
            table=finding.table,
            column=finding.column,
            finding_type=finding.finding_type,
            summary=finding.summary,
        )
        for finding in findings
    ]
    for contract in contracts.values():
        items += [
            Item(
                kind="look",
                contract_id=contract.contract_id,
                table=column.table,
                column=column.name,
                finding_type=FindingType.UNDECLARED,
            )
            for column in undeclared_columns(contract, snapshot.columns, findings)
            if column.table in snapshot.profiles
        ]
    return items


def work_through(
    client: LLMClient, items: list[Item], snapshot: Snapshot, search: PolicySearch, budget: Budget
) -> list[Worked]:
    """Hold one conversation per item. One that fails doesn't stop the others."""
    done: list[Worked] = []
    for item in items:
        toolbox = Toolbox(item, snapshot, search)
        problem = ""
        try:
            converse(client, INSTRUCTIONS, question(item), toolbox, budget)
        except LLMFailed as error:
            problem = f"llm_failed: {error}"
        except LimitReached as error:
            problem = f"limit_reached: {error}"
        done.append(Worked(item, toolbox.accepted, toolbox.rejections, problem))
        if problem.startswith("limit_reached"):
            # The rest is listed as not done, never left out.
            done += [Worked(left, problem=problem) for left in items[len(done) :]]
            break
    return done
