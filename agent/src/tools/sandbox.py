"""Shell sandbox for executing read-only commands against the knowledge base.

Security model ported from knowledge-agent-template's shell-policy.ts.
Only allows a restricted set of read-only Unix commands, blocks dangerous
patterns, and validates all paths stay within the knowledge base directory.
"""

import asyncio
import os
import re

ALLOWED_COMMANDS = frozenset({
    # File discovery
    "find", "ls", "tree",
    # Content search
    "grep", "egrep", "fgrep",
    # File reading
    "cat", "head", "tail",
    # Text processing
    "wc", "sort", "uniq", "cut", "awk", "sed", "tr", "column",
    # Utilities
    "echo", "printf", "test", "[", "true", "false",
    "basename", "dirname", "realpath", "file", "stat",
    "du", "diff", "comm", "xargs", "tee",
    "md5sum", "sha256sum",
})

BLOCKED_PATTERNS = [
    re.compile(r"\$\("),              # command substitution $(...)
    re.compile(r"`[^`]+`"),           # backtick substitution
    re.compile(r"\beval\b"),
    re.compile(r"\bexec\b"),
    re.compile(r"\bsource\b"),
    re.compile(r"\bbash\b"),
    re.compile(r"(?:^|\s)sh(?:\s|$)"),   # "sh" as a standalone command, not "-sh" flag
    re.compile(r"\bzsh\b"),
    re.compile(r"\benv\b"),
    re.compile(r"(?<!\d)>\s*[^\s|]"),  # write redirection, but allow 2>/dev/null
    re.compile(r"\bpython[23]?\b"),
    re.compile(r"\bnode\b"),
    re.compile(r"\bperl\b"),
    re.compile(r"\bruby\b"),
    re.compile(r"\bcurl\b"),
    re.compile(r"\bwget\b"),
    re.compile(r"\bgit\b"),
    re.compile(r"\bssh\b"),
    re.compile(r"\bsudo\b"),
    re.compile(r"\brm\b"),
    re.compile(r"\bmv\b"),
    re.compile(r"\bcp\b"),
    re.compile(r"\bmkdir\b"),
    re.compile(r"\bchmod\b"),
    re.compile(r"\bchown\b"),
    re.compile(r"\bkill\b"),
    re.compile(r"\bnc\b"),
    re.compile(r"\bncat\b"),
    re.compile(r"\bdd\b"),
    re.compile(r"\bmkfifo\b"),
]

MAX_OUTPUT_BYTES = 50_000
COMMAND_TIMEOUT_SEC = 30
SAFE_ENV = {
    "PATH": "/usr/bin:/bin:/usr/local/bin",
    "HOME": "/tmp",
    "LANG": "C.UTF-8",
}


class CommandValidationError(Exception):
    """Raised when a command fails security validation."""


def validate_command(command: str, base_dir: str) -> None:
    """Validate a shell command against the security policy.

    Raises CommandValidationError if the command is not allowed.
    """
    if not command or not command.strip():
        raise CommandValidationError("Empty command")

    # Check blocked patterns
    for pattern in BLOCKED_PATTERNS:
        if pattern.search(command):
            raise CommandValidationError(
                f"Blocked pattern detected in: {command[:100]}"
            )

    # Split on pipes, &&, ||, ; to check each segment
    segments = re.split(r"\s*(?:\|(?!\|)|\|\||&&|;)\s*", command)
    for segment in segments:
        segment = segment.strip()
        if not segment:
            continue

        # Extract the command name (skip leading env-var assignments like FOO=bar)
        words = segment.split()
        cmd_name = None
        for word in words:
            if "=" not in word:
                cmd_name = word
                break
        if cmd_name is None:
            cmd_name = words[0] if words else ""

        if cmd_name not in ALLOWED_COMMANDS:
            raise CommandValidationError(f"Command not allowed: {cmd_name}")

    # Validate paths don't escape the sandbox
    _validate_paths(command, base_dir)


def _validate_paths(command: str, base_dir: str) -> None:
    """Check that no path arguments escape the knowledge base directory."""
    base_resolved = os.path.realpath(base_dir)

    # Match absolute paths and ../ relative paths in the command
    path_pattern = re.compile(r"""(?:^|\s)((?:/[^\s|;&>"']+)|(?:\.\./[^\s|;&>"']+))""")
    for match in path_pattern.finditer(command):
        token = match.group(1).strip("'\"")

        if token.startswith("../"):
            raise CommandValidationError(
                f"Path traversal not allowed: {token}"
            )

        if token.startswith("/"):
            # Allow standard system paths that commands need
            safe_prefixes = ("/dev/null", "/dev/stdin", "/dev/stdout", "/dev/stderr")
            if any(token.startswith(p) for p in safe_prefixes):
                continue

            resolved = os.path.realpath(token)
            if resolved != base_resolved and not resolved.startswith(base_resolved + os.sep):
                raise CommandValidationError(
                    f"Path outside sandbox: {token}"
                )


class SandboxExecutor:
    """Executes validated shell commands within the knowledge base directory."""

    def __init__(self, base_dir: str):
        self.base_dir = os.path.realpath(base_dir)

    async def execute(self, command: str) -> dict:
        """Execute a single validated command.

        Returns dict with stdout, stderr, exit_code.
        """
        validate_command(command, self.base_dir)

        try:
            proc = await asyncio.create_subprocess_shell(
                command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=self.base_dir,
                env=SAFE_ENV,
            )
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(),
                timeout=COMMAND_TIMEOUT_SEC,
            )
            return {
                "stdout": stdout.decode("utf-8", errors="replace")[:MAX_OUTPUT_BYTES],
                "stderr": stderr.decode("utf-8", errors="replace")[:MAX_OUTPUT_BYTES],
                "exit_code": proc.returncode or 0,
            }
        except asyncio.TimeoutError:
            proc.kill()
            return {
                "stdout": "",
                "stderr": f"Command timed out after {COMMAND_TIMEOUT_SEC}s",
                "exit_code": 124,
            }

    async def execute_batch(self, commands: list[str]) -> list[dict]:
        """Execute multiple commands sequentially, returning results for each."""
        results = []
        for cmd in commands[:10]:  # Cap at 10 commands per batch
            result = await self.execute(cmd)
            results.append({"command": cmd, **result})
        return results
