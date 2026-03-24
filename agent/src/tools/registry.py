"""Tool definitions for the LLM agent in OpenAI function-calling format."""

from .sandbox import SandboxExecutor

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "bash",
            "description": (
                "Execute a read-only bash command in the knowledge base. "
                "Use grep, find, cat, head, tail, ls, wc, sort, etc. to search and read files. "
                "Only read-only commands are allowed."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {
                        "type": "string",
                        "description": "The bash command to execute",
                    },
                },
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "bash_batch",
            "description": (
                "Execute multiple read-only bash commands in a single request. "
                "More efficient than sequential bash calls. Max 10 commands. "
                "Preferred over individual bash calls."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "commands": {
                        "type": "array",
                        "items": {"type": "string"},
                        "minItems": 1,
                        "maxItems": 10,
                        "description": "Array of bash commands to execute",
                    },
                },
                "required": ["commands"],
            },
        },
    },
]


def format_result(command: str, result: dict) -> str:
    """Format a single command execution result for the LLM."""
    parts = [f"$ {command}"]
    if result["stdout"]:
        parts.append(result["stdout"])
    if result["stderr"]:
        parts.append(f"stderr: {result['stderr']}")
    if result["exit_code"] != 0:
        parts.append(f"exit code: {result['exit_code']}")
    return "\n".join(parts)


async def execute_tool(executor: SandboxExecutor, tool_name: str, args: dict) -> str:
    """Execute a tool call and return formatted output for the LLM."""
    if tool_name == "bash":
        result = await executor.execute(args["command"])
        return format_result(args["command"], result)

    if tool_name == "bash_batch":
        outputs = []
        for cmd in args["commands"]:
            result = await executor.execute(cmd)
            outputs.append(format_result(cmd, result))
        return "\n---\n".join(outputs)

    return f"Unknown tool: {tool_name}"
