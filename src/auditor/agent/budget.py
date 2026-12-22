"""Stops the agent before it spends too much. The Google budget only sends alerts."""

from dataclasses import dataclass

from auditor.core.models import LLMStep, ToolResult
from auditor.core.ports import LLMChat, LLMFailed

MAX_TOKENS_IN = 200_000
MAX_TOKENS_OUT = 20_000
MAX_OUT_PER_CALL = 1_024
# With fewer tokens than this left, no useful answer fits, so the call isn't made.
MIN_OUT_PER_CALL = 128


class LimitReached(Exception):
    """The next call doesn't fit in the run's budget, so it was not made."""


@dataclass
class Budget:
    """What one run has used so far, over all its conversations."""

    tokens_in: int = 0
    tokens_out: int = 0
    calls: int = 0

    # REVIEW: this runs before each call, so a call that doesn't fit is never made. Checking
    # afterwards would notice the spending only when it is too late.
    def allow(self, next_tokens_in: int) -> int:
        """Return how many tokens the next call may produce, or raise LimitReached."""
        if self.tokens_in + next_tokens_in > MAX_TOKENS_IN:
            raise LimitReached("tokens in")
        left = MAX_TOKENS_OUT - self.tokens_out
        if left < MIN_OUT_PER_CALL:
            raise LimitReached("tokens out")
        return min(left, MAX_OUT_PER_CALL)

    def charge(self, tokens_in: int, tokens_out: int) -> None:
        """Record what a call used."""
        self.tokens_in += tokens_in
        self.tokens_out += tokens_out
        self.calls += 1


def ask(chat: LLMChat, message: str | list[ToolResult], budget: Budget) -> LLMStep:
    """Send one message, if it fits in the budget, and record what it cost."""
    expected = chat.count_next(message)
    allowed = budget.allow(expected)
    try:
        step = chat.send(message, allowed)
    except LLMFailed:
        # It may have been billed, and nobody can say how much, so assume the most.
        budget.charge(expected, allowed)
        raise
    budget.charge(step.tokens_in, step.tokens_out)
    return step
