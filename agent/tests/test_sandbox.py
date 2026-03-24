"""Tests for the shell sandbox command validation and execution."""

import asyncio
import os
import tempfile

import pytest

from src.tools.sandbox import (
    CommandValidationError,
    SandboxExecutor,
    validate_command,
)


@pytest.fixture
def sandbox_dir():
    """Create a temporary directory with test files for sandbox testing."""
    with tempfile.TemporaryDirectory() as tmpdir:
        # Create some test files
        os.makedirs(os.path.join(tmpdir, "docs"))
        with open(os.path.join(tmpdir, "README.md"), "w") as f:
            f.write("# Test Knowledge Base\nThis is a test.\n")
        with open(os.path.join(tmpdir, "docs", "guide.md"), "w") as f:
            f.write("# Guide\nSome guide content.\nKeyword: foobar\n")
        with open(os.path.join(tmpdir, "docs", "api.md"), "w") as f:
            f.write("# API Reference\nEndpoint: /api/query\n")
        yield tmpdir


# --- Allowed commands ---


class TestAllowedCommands:
    def test_grep(self, sandbox_dir):
        validate_command('grep -r "test" .', sandbox_dir)

    def test_grep_recursive_files(self, sandbox_dir):
        validate_command('grep -rl "keyword" . --include="*.md"', sandbox_dir)

    def test_find(self, sandbox_dir):
        validate_command('find . -name "*.md"', sandbox_dir)

    def test_cat(self, sandbox_dir):
        validate_command("cat README.md", sandbox_dir)

    def test_head(self, sandbox_dir):
        validate_command("head -100 docs/guide.md", sandbox_dir)

    def test_tail(self, sandbox_dir):
        validate_command("tail -20 docs/guide.md", sandbox_dir)

    def test_ls(self, sandbox_dir):
        validate_command("ls -la docs/", sandbox_dir)

    def test_wc(self, sandbox_dir):
        validate_command("wc -l docs/guide.md", sandbox_dir)

    def test_tree(self, sandbox_dir):
        validate_command("tree .", sandbox_dir)

    def test_sort(self, sandbox_dir):
        validate_command("sort docs/guide.md", sandbox_dir)

    def test_pipe_chain(self, sandbox_dir):
        validate_command('grep -rl "test" . | head -5', sandbox_dir)

    def test_pipe_with_wc(self, sandbox_dir):
        validate_command('find . -name "*.md" | wc -l', sandbox_dir)

    def test_awk(self, sandbox_dir):
        validate_command("awk '{print $1}' docs/guide.md", sandbox_dir)

    def test_sed_read(self, sandbox_dir):
        validate_command("sed -n '1,5p' docs/guide.md", sandbox_dir)

    def test_diff(self, sandbox_dir):
        validate_command("diff docs/guide.md docs/api.md", sandbox_dir)

    def test_echo(self, sandbox_dir):
        validate_command('echo "hello"', sandbox_dir)

    def test_stat(self, sandbox_dir):
        validate_command("stat docs/guide.md", sandbox_dir)

    def test_du(self, sandbox_dir):
        validate_command("du -sh docs/", sandbox_dir)

    def test_cut(self, sandbox_dir):
        validate_command("cut -d: -f1 docs/guide.md", sandbox_dir)

    def test_uniq(self, sandbox_dir):
        validate_command("sort docs/guide.md | uniq", sandbox_dir)

    def test_and_chain(self, sandbox_dir):
        validate_command('grep -rl "test" . && echo "found"', sandbox_dir)


# --- Blocked commands ---


class TestBlockedCommands:
    def test_rm(self, sandbox_dir):
        with pytest.raises(CommandValidationError):
            validate_command("rm -rf .", sandbox_dir)

    def test_mv(self, sandbox_dir):
        with pytest.raises(CommandValidationError):
            validate_command("mv file1 file2", sandbox_dir)

    def test_cp(self, sandbox_dir):
        with pytest.raises(CommandValidationError):
            validate_command("cp file1 file2", sandbox_dir)

    def test_mkdir(self, sandbox_dir):
        with pytest.raises(CommandValidationError):
            validate_command("mkdir evil", sandbox_dir)

    def test_curl(self, sandbox_dir):
        with pytest.raises(CommandValidationError):
            validate_command("curl http://evil.com", sandbox_dir)

    def test_wget(self, sandbox_dir):
        with pytest.raises(CommandValidationError):
            validate_command("wget http://evil.com", sandbox_dir)

    def test_python(self, sandbox_dir):
        with pytest.raises(CommandValidationError):
            validate_command('python -c "import os; os.system(\'rm -rf /\')"', sandbox_dir)

    def test_python3(self, sandbox_dir):
        with pytest.raises(CommandValidationError):
            validate_command("python3 script.py", sandbox_dir)

    def test_node(self, sandbox_dir):
        with pytest.raises(CommandValidationError):
            validate_command("node -e 'process.exit(1)'", sandbox_dir)

    def test_bash(self, sandbox_dir):
        with pytest.raises(CommandValidationError):
            validate_command("bash -c 'echo pwned'", sandbox_dir)

    def test_sh(self, sandbox_dir):
        with pytest.raises(CommandValidationError):
            validate_command("sh -c 'echo pwned'", sandbox_dir)

    def test_git(self, sandbox_dir):
        with pytest.raises(CommandValidationError):
            validate_command("git status", sandbox_dir)

    def test_ssh(self, sandbox_dir):
        with pytest.raises(CommandValidationError):
            validate_command("ssh user@host", sandbox_dir)

    def test_sudo(self, sandbox_dir):
        with pytest.raises(CommandValidationError):
            validate_command("sudo cat /etc/passwd", sandbox_dir)

    def test_chmod(self, sandbox_dir):
        with pytest.raises(CommandValidationError):
            validate_command("chmod 777 file", sandbox_dir)

    def test_kill(self, sandbox_dir):
        with pytest.raises(CommandValidationError):
            validate_command("kill -9 1", sandbox_dir)

    def test_nc(self, sandbox_dir):
        with pytest.raises(CommandValidationError):
            validate_command("nc -l 4444", sandbox_dir)

    def test_eval(self, sandbox_dir):
        with pytest.raises(CommandValidationError):
            validate_command("eval 'rm -rf /'", sandbox_dir)

    def test_empty_command(self, sandbox_dir):
        with pytest.raises(CommandValidationError):
            validate_command("", sandbox_dir)

    def test_whitespace_only(self, sandbox_dir):
        with pytest.raises(CommandValidationError):
            validate_command("   ", sandbox_dir)


# --- Blocked patterns (injection attempts) ---


class TestBlockedPatterns:
    def test_command_substitution(self, sandbox_dir):
        with pytest.raises(CommandValidationError):
            validate_command("echo $(cat /etc/passwd)", sandbox_dir)

    def test_backtick_substitution(self, sandbox_dir):
        with pytest.raises(CommandValidationError):
            validate_command("echo `whoami`", sandbox_dir)

    def test_write_redirect(self, sandbox_dir):
        with pytest.raises(CommandValidationError):
            validate_command("echo pwned > /tmp/evil", sandbox_dir)

    def test_env_command(self, sandbox_dir):
        with pytest.raises(CommandValidationError):
            validate_command("env PATH=/evil cat /etc/passwd", sandbox_dir)

    def test_source_command(self, sandbox_dir):
        with pytest.raises(CommandValidationError):
            validate_command("source /etc/profile", sandbox_dir)

    def test_exec_command(self, sandbox_dir):
        with pytest.raises(CommandValidationError):
            validate_command("exec /bin/bash", sandbox_dir)


# --- Path traversal ---


class TestPathValidation:
    def test_parent_traversal(self, sandbox_dir):
        with pytest.raises(CommandValidationError):
            validate_command("cat ../../../etc/passwd", sandbox_dir)

    def test_absolute_path_outside(self, sandbox_dir):
        with pytest.raises(CommandValidationError):
            validate_command("cat /etc/passwd", sandbox_dir)

    def test_absolute_path_inside(self, sandbox_dir):
        # Should pass — path is inside the sandbox
        validate_command(f"cat {sandbox_dir}/README.md", sandbox_dir)

    def test_dev_null_allowed(self, sandbox_dir):
        validate_command("grep test . 2>/dev/null", sandbox_dir)

    def test_absolute_path_outside_sneaky(self, sandbox_dir):
        with pytest.raises(CommandValidationError):
            validate_command("cat /tmp/evil", sandbox_dir)


# --- Execution tests ---


class TestSandboxExecution:
    def test_cat_file(self, sandbox_dir):
        executor = SandboxExecutor(sandbox_dir)
        result = asyncio.get_event_loop().run_until_complete(
            executor.execute("cat README.md")
        )
        assert result["exit_code"] == 0
        assert "Test Knowledge Base" in result["stdout"]

    def test_grep_search(self, sandbox_dir):
        executor = SandboxExecutor(sandbox_dir)
        result = asyncio.get_event_loop().run_until_complete(
            executor.execute('grep -r "foobar" .')
        )
        assert result["exit_code"] == 0
        assert "foobar" in result["stdout"]

    def test_find_files(self, sandbox_dir):
        executor = SandboxExecutor(sandbox_dir)
        result = asyncio.get_event_loop().run_until_complete(
            executor.execute('find . -name "*.md"')
        )
        assert result["exit_code"] == 0
        assert "README.md" in result["stdout"]
        assert "guide.md" in result["stdout"]

    def test_pipe_chain(self, sandbox_dir):
        executor = SandboxExecutor(sandbox_dir)
        result = asyncio.get_event_loop().run_until_complete(
            executor.execute('grep -rl "content" . | head -5')
        )
        assert result["exit_code"] == 0
        assert "guide.md" in result["stdout"]

    def test_blocked_command_not_executed(self, sandbox_dir):
        executor = SandboxExecutor(sandbox_dir)
        with pytest.raises(CommandValidationError):
            asyncio.get_event_loop().run_until_complete(
                executor.execute("rm README.md")
            )
        # File should still exist
        assert os.path.exists(os.path.join(sandbox_dir, "README.md"))

    def test_batch_execution(self, sandbox_dir):
        executor = SandboxExecutor(sandbox_dir)
        results = asyncio.get_event_loop().run_until_complete(
            executor.execute_batch([
                "cat README.md",
                'find . -name "*.md"',
                'grep -r "Endpoint" .',
            ])
        )
        assert len(results) == 3
        assert all(r["exit_code"] == 0 for r in results)
        assert "Test Knowledge Base" in results[0]["stdout"]
        assert "README.md" in results[1]["stdout"]
        assert "Endpoint" in results[2]["stdout"]

    def test_batch_capped_at_10(self, sandbox_dir):
        executor = SandboxExecutor(sandbox_dir)
        commands = ["echo hello"] * 15
        results = asyncio.get_event_loop().run_until_complete(
            executor.execute_batch(commands)
        )
        assert len(results) == 10

    def test_nonexistent_file_returns_error(self, sandbox_dir):
        executor = SandboxExecutor(sandbox_dir)
        result = asyncio.get_event_loop().run_until_complete(
            executor.execute("cat nonexistent.md")
        )
        assert result["exit_code"] != 0
