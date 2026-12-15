# MCP server

Scrawly exposes 28 tools, resources, and prompts over stdio or streamable HTTP.

```json
{
  "mcpServers": {
    "scrawly": {
      "command": "/path/to/.venv/bin/python",
      "args": ["-m", "sentinelseo.mcp.server"],
      "env": {"SCRAWLY_DB_PATH": "/absolute/path/to/scrawly.db"}
    }
  }
}
```

For HTTP, set `SCRAWLY_MCP_TRANSPORT=http`, bind to loopback, and set `SCRAWLY_MCP_TOKEN`. Clients send `Authorization: Bearer <token>`. Write tools require `confirm=True` and the WordPress host must be in `SCRAWLY_MCP_ALLOWED_HOSTS`.
