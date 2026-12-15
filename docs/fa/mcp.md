# سرور MCP

اسکراولی ۲۸ ابزار، منبع و دستورالعمل را از طریق stdio یا streamable HTTP ارائه میدهد.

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

برای حالت HTTP، متغیر `SCRAWLY_MCP_TRANSPORT=http` را تنظیم کنید، سرور را روی loopback ببندید و `SCRAWLY_MCP_TOKEN` را تعیین کنید. کلاینتها هدر `Authorization: Bearer <token>` میفرستند. ابزارهای نویسنده نیاز به `confirm=True` دارند و میزبان WordPress باید در `SCRAWLY_MCP_ALLOWED_HOSTS` باشد.
