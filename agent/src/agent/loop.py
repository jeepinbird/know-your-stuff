"""Core agentic tool-use loop.

Implements the cycle: LLM plans search → executes tools → feeds results back → repeats → synthesizes answer.
"""

import json
import logging
import re
import time

from ..config import settings
from ..llm.client import get_client
from ..prompts.shared import apply_complexity
from ..prompts.system import SYSTEM_PROMPT
from ..schemas import QueryRequest, QueryResponse, SourceRef, TokenUsage, ToolCallRecord
from ..tools.registry import TOOLS, execute_tool
from ..tools.sandbox import SandboxExecutor
from .policy import should_force_text
from .router import route_question

logger = logging.getLogger(__name__)


async def run_agent(req: QueryRequest) -> QueryResponse:
    """Run the full agentic loop for a user question."""
    start = time.monotonic()
    client = get_client()

    knowledge_path = req.knowledge_path or settings.knowledge_path
    executor = SandboxExecutor(base_dir=knowledge_path)

    # Route question to determine complexity, model, and step budget
    has_history = bool(req.prior_turns)
    routing = await route_question(client, req.question, has_history=has_history)
    logger.info(
        "Routed question: complexity=%s model=%s max_steps=%d reason=%s prior_turns=%d",
        routing.complexity, routing.model, routing.max_steps, routing.reasoning,
        len(req.prior_turns),
    )

    effective_model = req.model or routing.model or settings.default_model
    max_steps = req.max_steps or routing.max_steps

    # Build system prompt with complexity hints
    system_prompt = apply_complexity(SYSTEM_PROMPT, routing)

    # Add multi-turn context hint if continuing a conversation
    if has_history:
        system_prompt += (
            "\n\n## Conversation Context\n"
            "You are in a multi-turn conversation. Prior questions and answers are "
            "provided in the message history. When the user refers to previous context "
            '(e.g., "that file", "the second one", "can you elaborate"), use the '
            "conversation history to understand what they're referring to. You may "
            "re-search if the prior answer's information is insufficient, but prefer "
            "building on what was already found."
        )

    # Initialize conversation with system prompt
    messages: list[dict] = [{"role": "system", "content": system_prompt}]

    # Inject prior turns as user/assistant pairs
    for turn in req.prior_turns:
        messages.append({"role": "user", "content": turn.question})
        assistant_content = turn.answer
        if turn.sources:
            source_paths = ", ".join(s.path for s in turn.sources)
            assistant_content += f"\n\n_Sources: {source_paths}_"
        messages.append({"role": "assistant", "content": assistant_content})

    # Current question
    messages.append({"role": "user", "content": req.question})

    tool_call_records: list[ToolCallRecord] = []
    total_usage = TokenUsage()
    step = 0

    # Agentic loop
    while step < max_steps:
        force_text = should_force_text(step, max_steps)

        kwargs: dict = {
            "model": effective_model,
            "messages": messages,
        }
        if not force_text:
            kwargs["tools"] = TOOLS
            kwargs["tool_choice"] = "auto"

        response = await client.chat.completions.create(**kwargs)
        choice = response.choices[0]
        message = choice.message

        # Accumulate token usage
        if response.usage:
            total_usage.input_tokens += response.usage.prompt_tokens
            total_usage.output_tokens += response.usage.completion_tokens
            total_usage.total_tokens += response.usage.total_tokens

        # Append assistant message to conversation
        logger.debug(
            "Step %d/%d force_text=%s tool_calls=%s content_len=%d",
            step, max_steps, force_text,
            bool(message.tool_calls),
            len(message.content or ""),
        )
        msg_dict = {"role": "assistant", "content": message.content or ""}
        if message.tool_calls:
            msg_dict["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments,
                    },
                }
                for tc in message.tool_calls
            ]
        messages.append(msg_dict)

        # If no tool calls, we have our final answer
        if not message.tool_calls:
            break

        # Execute each tool call
        for tool_call in message.tool_calls:
            fn = tool_call.function
            tool_start = time.monotonic()

            try:
                args = json.loads(fn.arguments)
                result = await execute_tool(executor, fn.name, args)
            except Exception as e:
                result = f"Error: {e}"

            tool_duration = int((time.monotonic() - tool_start) * 1000)
            tool_call_records.append(ToolCallRecord(
                tool=fn.name,
                input=fn.arguments,
                output=result[:5000],
                duration_ms=tool_duration,
            ))

            messages.append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": result,
            })

        step += 1

    # Extract answer from last assistant message
    answer = _extract_answer(messages)

    # Extract source file references from tool call outputs
    sources = _extract_sources(tool_call_records, knowledge_path)

    duration_ms = int((time.monotonic() - start) * 1000)

    return QueryResponse(
        answer=answer,
        sources=sources,
        tool_calls=tool_call_records,
        model=effective_model,
        duration_ms=duration_ms,
        token_usage=total_usage,
    )


def _extract_answer(messages: list[dict]) -> str:
    """Get the final text answer from the conversation history."""
    for msg in reversed(messages):
        if msg.get("role") == "assistant":
            content = _strip_think_tags(msg.get("content", ""))
            if content:
                return content
    return "I was unable to generate an answer."


def _strip_think_tags(text: str) -> str:
    """Remove <think>...</think> blocks that some models (e.g. Qwen) produce."""
    if not text:
        return ""
    return re.sub(r"<think>[\s\S]*?</think>\s*", "", text).strip()


def _extract_sources(tool_calls: list[ToolCallRecord], knowledge_path: str) -> list[SourceRef]:
    """Extract unique file paths referenced in tool call outputs."""
    seen: set[str] = set()
    sources: list[SourceRef] = []

    # Match file paths that look like markdown files in tool output
    path_pattern = re.compile(r"(?:^|\s)\./?([\w/._-]+\.(?:md|mdx|txt|yml|yaml|json))", re.MULTILINE)

    for tc in tool_calls:
        for match in path_pattern.finditer(tc.output):
            path = match.group(1)
            if path not in seen:
                seen.add(path)
                sources.append(SourceRef(path=path))

    return sources
