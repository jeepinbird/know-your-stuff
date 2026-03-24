"""Step budget enforcement for the agentic loop."""


def should_force_text(step: int, max_steps: int) -> bool:
    """Return True if the agent should be forced to produce a text-only response.

    Reserves the last 2 steps for generating the final answer, preventing
    the agent from exhausting its budget on tool calls without ever responding.
    """
    return step >= max_steps - 2
