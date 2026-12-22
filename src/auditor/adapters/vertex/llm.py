"""Talks to Gemini on Vertex AI."""

import json

from google import genai
from google.genai import errors, types

from auditor.core.models import LLMStep, ToolCall, ToolResult, ToolSpec
from auditor.core.ports import LLMFailed

LOCATION = "global"
TIMEOUT_MS = 60_000


class VertexClient:
    """Gemini, with one model for the whole run."""

    def __init__(self, project: str, model: str) -> None:
        # REVIEW: the SDK would retry a failed call by itself, and the budget wouldn't see it.
        self._client = genai.Client(
            vertexai=True,
            project=project,
            location=LOCATION,
            http_options=types.HttpOptions(
                timeout=TIMEOUT_MS, retry_options=types.HttpRetryOptions(attempts=1)
            ),
        )
        self._model = model

    def start_chat(self, instructions: str, tools: list[ToolSpec]) -> "VertexChat":
        """Begin a conversation. Nothing is sent yet."""
        return VertexChat(self._client, self._model, instructions, tools)


class VertexChat:
    """One conversation, kept in Gemini's own format.

    Gemini adds signatures to its replies and expects them back unchanged, so each reply is
    stored exactly as it came.
    """

    def __init__(
        self, client: genai.Client, model: str, instructions: str, tools: list[ToolSpec]
    ) -> None:
        self._client = client
        self._model = model
        self._instructions = instructions
        self._tools: types.ToolListUnion = [
            types.Tool(
                function_declarations=[
                    types.FunctionDeclaration(
                        name=tool.name,
                        description=tool.description,
                        parameters_json_schema=tool.parameters,
                    )
                    for tool in tools
                ]
            )
        ]
        # REVIEW: Google's count leaves out the tools' parameters: it said 112 for a call that used
        # 417. So the tools are counted as plain text, which gives more than they really use.
        tool_text = json.dumps([tool.model_dump() for tool in tools], ensure_ascii=False)
        self._counted_instructions = f"{instructions}\n{tool_text}"
        self._history: list[types.Content] = []
        self._last_calls: list[types.FunctionCall] = []

    def count_next(self, message: str | list[ToolResult]) -> int:
        """Return at least how many tokens `send` would take in. Counting is free."""
        try:
            counted = self._client.models.count_tokens(
                model=self._model,
                contents=[*self._history, self._content(message)],
                config=types.CountTokensConfig(system_instruction=self._counted_instructions),
            )
        except Exception as error:  # noqa: BLE001 - see _failed
            raise _failed(error) from None
        if counted.total_tokens is None:
            raise LLMFailed("NO_TOKEN_COUNT")
        return counted.total_tokens

    def send(self, message: str | list[ToolResult], max_tokens_out: int) -> LLMStep:
        """Send a question or the results of the last calls."""
        content = self._content(message)
        try:
            reply = self._client.models.generate_content(
                model=self._model,
                contents=[*self._history, content],
                config=types.GenerateContentConfig(
                    system_instruction=self._instructions,
                    tools=self._tools,
                    max_output_tokens=max_tokens_out,
                    thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel.LOW),
                    automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
                ),
            )
        except Exception as error:  # noqa: BLE001 - see _failed
            raise _failed(error) from None
        usage = reply.usage_metadata
        if usage is None or usage.prompt_token_count is None:
            raise LLMFailed("NO_USAGE")
        answer = reply.candidates[0].content if reply.candidates else None
        if answer:
            self._history += [content, answer]
        parts = (answer.parts if answer else None) or []
        self._last_calls = [part.function_call for part in parts if part.function_call]
        return LLMStep(
            calls=[ToolCall(name=c.name or "", args=c.args or {}) for c in self._last_calls],
            text="".join(part.text for part in parts if part.text and not part.thought),
            tokens_in=usage.prompt_token_count,
            tokens_out=(usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0),
        )

    def _content(self, message: str | list[ToolResult]) -> types.Content:
        """Turn a question, or the results of the last calls in their order, into a message."""
        if isinstance(message, str):
            return types.Content(role="user", parts=[types.Part(text=message)])
        answers = [
            types.FunctionResponse(id=call.id, name=result.name, response=result.result)
            for call, result in zip(self._last_calls, message, strict=True)
        ]
        return types.Content(
            role="user", parts=[types.Part(function_response=answer) for answer in answers]
        )


# REVIEW: every error is caught, whichever library it comes from. One that got through would skip
# the budget, and its message could repeat what was sent.
def _failed(error: Exception) -> LLMFailed:
    """Reduce an error to its kind, such as `RESOURCE_EXHAUSTED`, without its message."""
    status = error.status if isinstance(error, errors.APIError) else None
    return LLMFailed(status or type(error).__name__)
