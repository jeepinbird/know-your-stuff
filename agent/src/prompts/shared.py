"""Shared prompt utilities for complexity-based adjustments."""


def apply_complexity(system_prompt: str, routing) -> str:
    """Append complexity-specific hints to the system prompt."""
    hints = {
        "trivial": (
            "\n\n## Complexity: Trivial\n"
            "This is a simple question. Use at most 1-2 tool calls. "
            "If you already know the answer from context, respond directly."
        ),
        "simple": (
            "\n\n## Complexity: Simple\n"
            "This is a straightforward question. Use 1-3 tool calls. "
            "A single bash_batch with grep + read should suffice."
        ),
        "moderate": (
            "\n\n## Complexity: Moderate\n"
            "This question requires exploring multiple files. "
            "Use up to 5-6 tool calls. Start broad, then narrow down."
        ),
        "complex": (
            "\n\n## Complexity: Complex\n"
            "This is a deep question requiring thorough research. "
            "Use as many tool calls as needed (up to your step budget). "
            "Cross-reference multiple sources before synthesizing."
        ),
    }
    hint = hints.get(routing.complexity, hints["moderate"])
    return system_prompt + hint
