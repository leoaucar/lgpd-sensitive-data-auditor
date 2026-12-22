"""The conversation between the model and its tools."""

from auditor.agent.budget import Budget, ask
from auditor.agent.tools import Toolbox
from auditor.core.models import ToolResult
from auditor.core.ports import LLMClient

MAX_CALLS = 6


# REVIEW: this is the whole agent. The model asks for tools, the code runs them and sends the
# answers back, until something is accepted, the model stops asking or a limit is reached.
def converse(
    client: LLMClient, instructions: str, question: str, toolbox: Toolbox, budget: Budget
) -> None:
    """Hold one conversation. What was accepted and rejected is left in the toolbox.

    Raises LimitReached when the run's budget is used up, and LLMFailed when a call fails.
    """
    chat = client.start_chat(instructions, toolbox.specs)
    message: str | list[ToolResult] = question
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
