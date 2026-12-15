"""Bounded, read-only project tools for graph-authorized local Qwen work.

The model can inspect this checkout and run short Python snippets in a
read-only, network-isolated bubblewrap sandbox. It cannot edit project files,
read environment variables or credentials, or invoke a host shell through this
catalogue. Tool outputs and receipts are bounded independently.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import resource
import selectors
import shutil
import subprocess
import tempfile
import time
from typing import Any, Mapping


REPO_ROOT = Path(__file__).resolve().parents[1]
MAX_ARGUMENT_BYTES = 8_192
MAX_TOOL_OUTPUT = 6_000
MAX_READ_BYTES = 32_000
MAX_RANGE_SOURCE_BYTES = 4_000_000
MAX_READ_LINES = 400
MAX_CODE_BYTES = 6_000
# A graph-owned teacher request may need several targeted reads after its first
# search locates the relevant consumer. Keep both total calls and planning
# rounds bounded while allowing Qwen to inspect evidence iteratively.
MAX_TOOL_CALLS_PER_LESSON = 6
MAX_TOOL_ROUNDS_PER_LESSON = 3

TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "search_repo",
            "description": "Search tracked-style source, seed, and documentation files in the Ocelot checkout. Returns bounded matching lines.",
            "parameters": {
                "type": "object", "additionalProperties": False,
                "properties": {"query": {"type": "string", "minLength": 1, "maxLength": 200}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_repo_file",
            "description": "Read one text file from the Ocelot checkout, excluding hidden and credential-like paths. Whole-file reads are limited to 32 KB. For larger files, provide both 1-based start_line and end_line to read at most 400 lines and 32 KB of output.",
            "parameters": {
                "type": "object", "additionalProperties": False,
                "properties": {
                    "path": {"type": "string", "minLength": 1, "maxLength": 300},
                    "start_line": {"type": "integer", "minimum": 1},
                    "end_line": {"type": "integer", "minimum": 1},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_repo_symbol",
            "description": "Read a bounded excerpt of one named Python function, async function, or class from an Ocelot source file, including when the whole file is too large. Provide the checkout-relative path and exact symbol name; optional offset/line_limit select later lines of that symbol.",
            "parameters": {
                "type": "object", "additionalProperties": False,
                "properties": {
                    "path": {"type": "string", "minLength": 1, "maxLength": 300},
                    "symbol": {"type": "string", "minLength": 1, "maxLength": 160},
                    "offset": {"type": "integer", "minimum": 0, "maximum": 800},
                    "line_limit": {"type": "integer", "minimum": 1, "maximum": 160},
                },
                "required": ["path", "symbol"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_python_sandbox",
            "description": "Run a short standalone Python snippet in a private temporary directory with no project files, no network, and strict CPU/memory/output limits. Nothing written persists.",
            "parameters": {
                "type": "object", "additionalProperties": False,
                "properties": {
                    "code": {"type": "string", "minLength": 1, "maxLength": MAX_CODE_BYTES},
                    "stdin": {"type": "string", "maxLength": 4_000},
                },
                "required": ["code"],
            },
        },
    },
]


class QwenToolError(RuntimeError):
    pass


def _receipt(name: str, status: str, arguments: Mapping[str, Any], output: str,
             started: float) -> dict[str, Any]:
    args = json.dumps(arguments, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), default=str).encode("utf-8")
    raw = str(output).encode("utf-8", "replace")
    return {
        "tool_name": name[:80], "status": status[:32],
        "arguments_sha256": hashlib.sha256(args).hexdigest(),
        "output_sha256": hashlib.sha256(raw).hexdigest(),
        "output_bytes": min(len(raw), 2**31 - 1),
        "elapsed_ms": min(int((time.monotonic() - started) * 1000), 600_000),
        "access_policy": "repo_read_python_sandbox.v1",
    }


def _repo_path(path: str) -> Path:
    if not isinstance(path, str) or not path or "\x00" in path:
        raise QwenToolError("path must be non-empty text")
    candidate = (REPO_ROOT / path).resolve(strict=True)
    try:
        relative = candidate.relative_to(REPO_ROOT)
    except ValueError as exc:
        raise QwenToolError("path is outside the project checkout") from exc
    parts = {part.casefold() for part in relative.parts}
    if (any(part.startswith(".") for part in relative.parts)
            or parts.intersection({".git", ".venv", "venv", "node_modules"})
            or any(any(term in part for term in ("secret", "credential", "private_key"))
                   for part in parts)):
        raise QwenToolError("hidden, generated, or credential-like paths are excluded")
    if not candidate.is_file():
        raise QwenToolError("path is not a regular file")
    return candidate


def _search_repo(arguments: Mapping[str, Any]) -> str:
    query = arguments.get("query")
    if not isinstance(query, str) or not query.strip() or len(query) > 200:
        raise QwenToolError("query must be 1 to 200 characters")
    rg = shutil.which("rg")
    if not rg:
        raise QwenToolError("repository search tool unavailable")
    command = [
        rg, "--line-number", "--no-heading", "--max-count", "20",
        "--glob", "*.py", "--glob", "*.json", "--glob", "*.md",
        "--glob", "*.toml", "--glob", "!**/*secret*", "--glob", "!**/*credential*",
        "--glob", "!**/*.pem", "--glob", "!**/*.key", "--", query, ".",
    ]
    proc = None
    try:
        proc = subprocess.Popen(
            command, cwd=REPO_ROOT, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"},
        )
        chunks = bytearray()
        deadline = time.monotonic() + 6
        with selectors.DefaultSelector() as selector:
            selector.register(proc.stdout, selectors.EVENT_READ)
            while time.monotonic() < deadline and len(chunks) <= MAX_TOOL_OUTPUT:
                ready = selector.select(max(0, deadline - time.monotonic()))
                if not ready:
                    break
                block = os.read(proc.stdout.fileno(), min(2048, MAX_TOOL_OUTPUT + 1 - len(chunks)))
                if not block:
                    break
                chunks.extend(block)
        truncated = len(chunks) > MAX_TOOL_OUTPUT or proc.poll() is None
        if proc.poll() is None:
            proc.kill()
        proc.wait(timeout=1)
    except subprocess.TimeoutExpired as exc:
        if proc is not None and proc.poll() is None:
            proc.kill()
            proc.wait()
        raise QwenToolError("repository search exceeded 6 seconds") from exc
    except OSError as exc:
        if proc is not None and proc.poll() is None:
            proc.kill()
            proc.wait()
        raise QwenToolError("repository search failed") from exc
    if proc.returncode not in (0, 1, -9):
        raise QwenToolError("repository search failed")
    output = bytes(chunks[:MAX_TOOL_OUTPUT]).decode("utf-8", "replace")
    if truncated:
        output += "\n[output truncated]"
    return output or "No matching lines."


def _read_repo_file(arguments: Mapping[str, Any]) -> str:
    path = arguments.get("path")
    if not isinstance(path, str) or len(path) > 300:
        raise QwenToolError("path must be 1 to 300 characters")
    target = _repo_path(path)
    size = target.stat().st_size
    start_line, end_line = arguments.get("start_line"), arguments.get("end_line")
    ranged = start_line is not None or end_line is not None
    if ranged:
        if (not isinstance(start_line, int) or isinstance(start_line, bool)
                or not isinstance(end_line, int) or isinstance(end_line, bool)
                or start_line < 1 or end_line < start_line):
            raise QwenToolError(
                "line-range reads require start_line and end_line, with 1 <= start <= end")
        if end_line - start_line + 1 > MAX_READ_LINES:
            raise QwenToolError(f"line range exceeds the {MAX_READ_LINES}-line limit")
        if size > MAX_RANGE_SOURCE_BYTES:
            raise QwenToolError("source file exceeds the 4 MB line-range limit")
        try:
            with target.open("r", encoding="utf-8") as stream:
                selected = []
                for number, line in enumerate(stream, start=1):
                    if number < start_line:
                        continue
                    if number > end_line:
                        break
                    selected.append(f"{number}: {line}")
            output = "".join(selected)
        except (UnicodeDecodeError, OSError) as exc:
            raise QwenToolError("file is not readable UTF-8 text") from exc
        if len(output.encode("utf-8")) > MAX_READ_BYTES:
            raise QwenToolError("selected line range exceeds the 32 KB output limit; request fewer lines")
        if not selected:
            raise QwenToolError("requested line range contains no source lines")
        return output
    if size > MAX_READ_BYTES:
        raise QwenToolError(
            "file exceeds the 32 KB whole-file limit; request a bounded line range")
    try:
        return target.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError) as exc:
        raise QwenToolError("file is not readable UTF-8 text") from exc


def _read_repo_symbol(arguments: Mapping[str, Any]) -> str:
    """Read a bounded excerpt from a named source definition in a large file."""
    path = arguments.get("path")
    symbol = arguments.get("symbol")
    offset = arguments.get("offset", 0)
    line_limit = arguments.get("line_limit", 100)
    if not isinstance(path, str) or not isinstance(symbol, str):
        raise QwenToolError("path and symbol must be text")
    if (not symbol or len(symbol) > 160
            or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", symbol)):
        raise QwenToolError("symbol must be a Python identifier")
    if (not isinstance(offset, int) or isinstance(offset, bool)
            or offset < 0 or offset > 800):
        raise QwenToolError("offset must be an integer from 0 to 800")
    if (not isinstance(line_limit, int) or isinstance(line_limit, bool)
            or not 1 <= line_limit <= 160):
        raise QwenToolError("line_limit must be an integer from 1 to 160")
    target = _repo_path(path)
    if target.stat().st_size > MAX_RANGE_SOURCE_BYTES:
        raise QwenToolError("source file exceeds the 4 MB symbol-read limit")
    definition = re.compile(
        r"^\s*(?:async\s+)?(?:def|class)\s+" + re.escape(symbol) + r"\b")
    try:
        with target.open("r", encoding="utf-8") as stream:
            lines = stream.readlines()
    except (UnicodeDecodeError, OSError) as exc:
        raise QwenToolError("file is not readable UTF-8 text") from exc
    start = next((index for index, line in enumerate(lines)
                  if definition.match(line)), None)
    if start is None:
        raise QwenToolError(f"no function, async function, or class named {symbol!r} in file")
    selected = lines[start + offset:start + offset + line_limit]
    if not selected:
        raise QwenToolError("requested symbol offset contains no source lines")
    output_lines = [f"{path}:{start + offset + 1} (symbol {symbol})\n"]
    used = len(output_lines[0].encode("utf-8"))
    for line in selected:
        numbered = f"{start + offset + len(output_lines)}: {line}"
        encoded_size = len(numbered.encode("utf-8"))
        if used + encoded_size > MAX_READ_BYTES:
            output_lines.append("[excerpt truncated at 32 KB; request a smaller line_limit]\n")
            break
        output_lines.append(numbered)
        used += encoded_size
    if start + offset + len(selected) < len(lines):
        output_lines.append(
            f"[excerpt may continue; request offset {offset + len(selected)} for later lines]\n")
    return "".join(output_lines)


def _sandbox_limits() -> None:
    resource.setrlimit(resource.RLIMIT_CPU, (5, 5))
    resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024, 512 * 1024 * 1024))
    resource.setrlimit(resource.RLIMIT_FSIZE, (64 * 1024, 64 * 1024))
    resource.setrlimit(resource.RLIMIT_NOFILE, (32, 32))


def _run_python(arguments: Mapping[str, Any]) -> str:
    code = arguments.get("code")
    stdin = arguments.get("stdin", "")
    if not isinstance(code, str) or not code.strip() or len(code.encode()) > MAX_CODE_BYTES:
        raise QwenToolError("code must be 1 to 6 KB")
    if not isinstance(stdin, str) or len(stdin.encode()) > 4_000:
        raise QwenToolError("stdin exceeds the 4 KB limit")
    bwrap = shutil.which("bwrap")
    if not bwrap or not Path("/usr/bin/python3").is_file():
        raise QwenToolError("isolated Python sandbox unavailable")
    command = [
        bwrap, "--die-with-parent", "--unshare-all",
        "--ro-bind", "/usr", "/usr",
        "--symlink", "usr/lib", "/lib",
        "--symlink", "usr/lib64", "/lib64",
        "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--chdir", "/tmp",
        "/usr/bin/python3", "-I", "-S", "-c", code,
    ]
    try:
        # File-backed pipes plus RLIMIT_FSIZE keep a noisy snippet from making
        # subprocess.run buffer unbounded output in the daemon's memory.
        with tempfile.TemporaryFile() as stdout_file, tempfile.TemporaryFile() as stderr_file:
            result = subprocess.run(
                command, input=stdin, stdout=stdout_file, stderr=stderr_file,
                text=True, timeout=7, check=False,
                env={"PATH": "/usr/bin:/bin", "LC_ALL": "C",
                     "PYTHONDONTWRITEBYTECODE": "1"},
                preexec_fn=_sandbox_limits,
            )
            stdout_file.seek(0)
            stderr_file.seek(0)
            stdout = stdout_file.read(MAX_TOOL_OUTPUT + 1).decode("utf-8", "replace")
            stderr = stderr_file.read(1_001).decode("utf-8", "replace")
    except subprocess.TimeoutExpired as exc:
        raise QwenToolError("Python snippet exceeded the 7 second wall limit") from exc
    stdout = stdout[:MAX_TOOL_OUTPUT]
    stderr = stderr[:1_000]
    if result.returncode:
        detail = stderr.strip() or f"sandbox process exited {result.returncode}"
        return f"Python execution failed: {detail}\n{stdout}"[:MAX_TOOL_OUTPUT]
    return (stdout or "Python completed with no output.")[:MAX_TOOL_OUTPUT]


def execute_tool(name: str, arguments: Mapping[str, Any]) -> tuple[str, dict[str, Any]]:
    """Execute one registered tool and return bounded output plus a digest receipt."""
    started = time.monotonic()
    if not isinstance(arguments, Mapping):
        arguments = {}
    encoded = json.dumps(arguments, sort_keys=True, default=str).encode("utf-8")
    if len(encoded) > MAX_ARGUMENT_BYTES:
        output, status = "Tool arguments exceed the 8 KB limit.", "rejected"
    else:
        try:
            if name == "search_repo":
                output = _search_repo(arguments)
            elif name == "read_repo_file":
                output = _read_repo_file(arguments)
            elif name == "read_repo_symbol":
                output = _read_repo_symbol(arguments)
            elif name == "run_python_sandbox":
                output = _run_python(arguments)
            else:
                raise QwenToolError("tool is not in the registered catalogue")
            status = "completed"
        except QwenToolError as exc:
            output, status = str(exc), "failed"
        except Exception as exc:  # noqa: BLE001 -- tool failure is a recoverable receipt
            output, status = f"Tool failed: {type(exc).__name__}", "failed"
    output = output[:MAX_TOOL_OUTPUT]
    return output, _receipt(name, status, arguments, output, started)


__all__ = ["TOOL_DEFINITIONS", "MAX_TOOL_CALLS_PER_LESSON", "execute_tool"]
