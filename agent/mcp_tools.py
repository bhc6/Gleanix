# -*- coding: utf-8 -*-
"""
Generic MCP tool loader.

If `mcp_servers.json` exists in the project root, every tool exposed by the
listed MCP servers is loaded into the research ToolRegistry, namespaced as
`<server>__<tool>` to avoid collisions with built-in tools.

Config format (see mcp_servers.example.json):
[
  {"name": "github", "command": "npx", "args": ["-y", "@modelcontextprotocol/server-github"],
   "env": {"GITHUB_PERSONAL_ACCESS_TOKEN": "..."}},
  {"name": "remote", "url": "https://example.com/sse", "headers": {}}
]

SECURITY NOTE: MCP tools run with whatever privileges the server grants.
Research agents consume untrusted web content, so only list servers whose
tools are safe under prompt injection (read-only APIs are fine; anything
that writes/executes is not).
"""
import asyncio
import json
import os
import re
import sys

import config
from agent.tools import ToolRegistry


def _sanitize(name: str) -> str:
    """OpenAI function names: ^[a-zA-Z0-9_-]{1,64}$"""
    return re.sub(r"[^a-zA-Z0-9_-]", "_", name)[:64]


def _expand(value):
    """Expand "${VAR}" placeholders from the environment, so mcp_servers.json
    never has to contain literal secrets (keep them in .env)."""
    if isinstance(value, str) and value.startswith("${") and value.endswith("}"):
        return os.environ.get(value[2:-1], "")
    return value


def _register_mcp_tool(registry: ToolRegistry, session, server_name: str, tool):
    full_name = _sanitize(f"{server_name}__{tool.name}")
    props, required = {}, []
    if isinstance(getattr(tool, "inputSchema", None), dict):
        props = tool.inputSchema.get("properties") or {}
        required = tool.inputSchema.get("required") or []

    async def handler(**kwargs):
        try:
            result = await asyncio.wait_for(
                session.call_tool(tool.name, arguments=kwargs),
                timeout=config.MCP_CALL_TIMEOUT,
            )
            texts = [c.text for c in result.content if getattr(c, "type", "") == "text"]
            return "\n".join(texts) or "[MCP] Tool returned no text content."
        except asyncio.TimeoutError:
            return f"[ERROR] MCP tool {full_name} timed out after {config.MCP_CALL_TIMEOUT}s."
        except Exception as e:
            return f"[ERROR] MCP tool {full_name} failed: {e}"

    registry.register(full_name, {
        "type": "function",
        "function": {
            "name": full_name,
            "description": (tool.description or "")[:1024],
            "parameters": {"type": "object", "properties": props, "required": required},
        },
    }, handler)


async def load_mcp_servers(registry: ToolRegistry, stack, progress=print) -> int:
    """Connect all configured MCP servers; register their tools. Returns tool count.

    `stack` must be an AsyncExitStack owned by the orchestrator so sessions
    stay alive for the whole run and close cleanly afterwards.
    """
    path = config.MCP_SERVERS_FILE
    if not path.exists():
        return 0
    try:
        servers = json.loads(path.read_text(encoding="utf-8"))
        assert isinstance(servers, list)
    except Exception as e:
        progress(f"[MCP] Could not parse {path}: {e} — skipping MCP tools.")
        return 0

    try:
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.sse import sse_client
        from mcp.client.stdio import stdio_client
    except ImportError:
        progress("[MCP] mcp_servers.json found but the 'mcp' package is not installed "
                 "(pip install mcp) — skipping MCP tools.")
        return 0

    loaded = 0
    for s in servers:
        name = s.get("name") or "mcp"
        try:
            if s.get("url"):
                headers = {k: _expand(v) for k, v in (s.get("headers") or {}).items()}
                read, write = await stack.enter_async_context(
                    sse_client(s["url"], headers=headers))
            else:
                command = s["command"]
                # Windows convenience: npx -> npx.cmd
                if sys.platform == "win32" and command == "npx":
                    command = "npx.cmd"
                env = {**os.environ, **{k: _expand(v) for k, v in (s.get("env") or {}).items()}}
                params = StdioServerParameters(command=command, args=s.get("args") or [], env=env)
                read, write = await stack.enter_async_context(stdio_client(params))

            session = await stack.enter_async_context(ClientSession(read, write))
            await session.initialize()
            tools_res = await session.list_tools()
            for t in tools_res.tools:
                _register_mcp_tool(registry, session, name, t)
                loaded += 1
            progress(f"[MCP] Connected '{name}': {len(tools_res.tools)} tools registered.")
        except Exception as e:
            progress(f"[MCP] Failed to connect '{name}': {e} — continuing without it.")
    return loaded
