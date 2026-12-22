"""Typed stdio adapter for the forge CLI using the official MCP SDK.

Start it with `python forge_mcp.py` (or `mcp.ps1`, or `python -m ror2forge.mcp_server`); nothing starts it
automatically. The server is named `forge`, so every tool is `forge_<name>`: the four fleet contract tools
(plan, capabilities, doctor, run) plus typed shortcuts for the mod loop. Needs the pinned workspace .venv.
Diagnostics go to stderr; stdout belongs to MCP.
"""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
from typing import Any, Literal

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from ror2forge import __version__

ROOT = Path(__file__).resolve().parents[1]
server = MCPServer(
    "forge", version=__version__, log_level="WARNING",
    instructions="Risk of Rain 2 Forge. Start with forge_plan(request), find a command with forge_capabilities, "
                 "call any CLI command with forge_run(args). Read ror2forge://agent-guide first. Installed games and "
                 "manager profiles are read-only. Builds are not runtime proof.",
)


def _run(*arguments: str) -> dict[str, Any]:
    # The executable and entrypoint are fixed; arguments never pass through a shell.
    try:
        result = subprocess.run(
            [sys.executable, str(ROOT / "forge.py"), *arguments],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=600,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ToolError(str(error)) from error
    output = ((result.stderr or result.stdout) if result.returncode else result.stdout).strip()
    try:
        payload = json.loads(output)
    except json.JSONDecodeError as error:
        raise ToolError(output or f"Forge exited with code {result.returncode} without JSON.") from error
    if result.returncode:
        raise ToolError(json.dumps(payload, ensure_ascii=False))
    if not isinstance(payload, dict):
        raise ToolError("Forge returned an unexpected JSON value.")
    return payload


@server.tool()
def forge_plan(request: str) -> dict[str, Any]:
    """Route a plain-language mod request: the steps, the documents that matter and what to avoid. Call it first."""
    if not request.strip():
        raise ToolError('request is required, e.g. forge_plan(request="add a lunar item that doubles attack speed")')
    return _run("plan", request)


@server.tool()
def forge_capabilities(examples: bool = False) -> dict[str, Any]:
    """Every command and argument in this forge version; examples=true adds one working call per command."""
    return _run("capabilities", *(["--examples"] if examples else []))


@server.tool()
def forge_doctor(full: bool = False) -> dict[str, Any]:
    """Inspect installed RoR2, manager profiles and forge tools without changing them; full=true lists every profile manifest."""
    return _run("doctor", *(["--full"] if full else []))


@server.tool()
def forge_run(args: list[str]) -> dict[str, Any]:
    """Run any forge CLI command with an argument list (no shell), e.g. ["symbols", "CharacterBody"].

    Commands that write (new, build, package, bump, setup) do so inside the forge root only; check forge_plan first.
    """
    if not args or not all(isinstance(value, str) for value in args):
        raise ToolError('args must be a non-empty list of CLI arguments, e.g. forge_run(args=["doctor"])')
    return _run(*args)


@server.tool()
def forge_new(name: str, author: str, template: Literal["plugin", "stats", "item", "procedural"] = "plugin", description: str = "A Risk of Rain 2 mod.") -> dict[str, Any]:
    """Create a pinned mod project under projects/; refuses to replace an existing project."""
    return _run("new", name, "--author", author, "--template", template, "--description", description)


@server.tool()
def forge_build(name: str, locked: bool = False, offline: bool = False) -> dict[str, Any]:
    """Restore and compile an owned mod. Use locked after the initial dependency lock exists."""
    return _run("build", name, *( ["--locked"] if locked else []), *( ["--offline"] if offline else []))


@server.tool()
def forge_inspect(type_name: str, assembly: str | None = None, member: str | None = None, outline: bool = False,
                  find: str | None = None) -> dict[str, Any]:
    """Decompile an exact type (default: installed RoR2.dll). Start with outline=True or find=WORD (signatures only),
    then member=NAME for one body: whole types run to hundreds of KB."""
    return _run("inspect", type_name, *(["--assembly", assembly] if assembly else []), *(["--member", member] if member else []),
                *(["--outline"] if outline else []), *(["--find", find] if find else []))


@server.tool()
def forge_assets(query: str, asset_type: str | None = None, limit: int = 20) -> dict[str, Any]:
    """Exact Addressables addresses, types and GUIDs in the installed game, by address part or English in-game name."""
    return _run("assets", query, "--limit", str(limit), *(["--type", asset_type] if asset_type else []))


@server.tool()
def forge_package(name: str) -> dict[str, Any]:
    """Validate and package an owned mod for Thunderstore locally. Does not upload or deploy."""
    return _run("package", name)


@server.tool()
def forge_validate(path: str) -> dict[str, Any]:
    """Inspect a Thunderstore ZIP and its manifest/icon/layout without extracting or installing it."""
    return _run("validate", path)


@server.tool()
def forge_logs(path: str | None = None, lines: int = 200) -> dict[str, Any]:
    """Read and triage a bounded log tail; omitted path uses discovered RoR2 logs."""
    if not 1 <= lines <= 5000:
        raise ToolError("lines must be between 1 and 5000.")
    return _run("logs", "--lines", str(lines), *( ["--path", path] if path else []))


@server.tool()
def forge_lookup(namespace: str, name: str, version: str | None = None) -> dict[str, Any]:
    """Read one Thunderstore package's live metadata/dependencies; does not install it."""
    return _run("lookup", namespace, name, *( ["--version", version] if version else []))


@server.resource("ror2forge://agent-guide", mime_type="text/markdown")
def agent_guide() -> str:
    return (ROOT / "docs" / "AGENT_GUIDE.md").read_text(encoding="utf-8")


@server.resource("ror2forge://recipes", mime_type="text/markdown")
def recipes() -> str:
    return (ROOT / "docs" / "RECIPES.md").read_text(encoding="utf-8")


DRAIN_SECONDS = 660   # longer than the CLI timeout in _run, so a request already running is answered


def _message_id(item, request: bool):
    """The JSON-RPC id of a request (request=True) or of a response/error (request=False), else None."""
    message = getattr(item, "message", None)
    message = getattr(message, "root", message)
    has_method = getattr(message, "method", None) is not None
    return getattr(message, "id", None) if has_method == request else None


async def _serve_stdio() -> None:
    """Serve stdio and answer every request received before stdin closed.

    The SDK stops at end of input and cancels handlers that are still running, so a client that writes its
    requests and closes stdin (a pipe, a script, the agent-contract test) lost the last answers. This proxy
    holds the server's input open until every received request has its response, bounded by DRAIN_SECONDS.
    """
    import anyio
    from mcp.server.stdio import stdio_server
    from mcp.shared._context_streams import create_context_streams
    from mcp.shared.message import SessionMessage

    pending: set = set()
    lowlevel = server._lowlevel_server
    async with stdio_server() as (wire_in, wire_out):
        to_server, server_in = create_context_streams[SessionMessage | Exception](0)
        server_out, from_server = create_context_streams[SessionMessage](0)

        async def inbound() -> None:
            async with to_server:
                async for item in wire_in:
                    key = _message_id(item, request=True)
                    if key is not None:
                        pending.add(key)
                    await to_server.send(item)
                deadline = anyio.current_time() + DRAIN_SECONDS
                while pending and anyio.current_time() < deadline:
                    await anyio.sleep(0.05)

        async def outbound() -> None:
            async with wire_out, from_server:
                async for item in from_server:
                    pending.discard(_message_id(item, request=False))
                    await wire_out.send(item)

        async with anyio.create_task_group() as group:
            group.start_soon(inbound)
            group.start_soon(outbound)
            try:
                await lowlevel.run(server_in, server_out, lowlevel.create_initialization_options())
            finally:
                await server_out.aclose()


def main() -> None:
    import anyio
    anyio.run(_serve_stdio)


if __name__ == "__main__":
    main()
