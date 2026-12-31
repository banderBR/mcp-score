# MCP Score — installation for AI agents

MCP Score audits MCP servers and returns a quality and security score out
of 100. It runs as an MCP server over stdio (`mcp-score serve`) with tools
`score_server`, `score_tools`, `compare_scores`, `compare_servers`, and `leaderboard_lookup`. Zero dependencies,
Python 3.10+, MIT.

## Install

There is no PyPI release of this project yet — do not `pip install
mcp-score` (name unavailable on PyPI); the package will be `mcp-score-cli`.
Install from GitHub:

```bash
pip install git+https://github.com/banderBR/mcp-score
```

Verify:

```bash
mcp-score --version
```

## MCP client configuration

After installing, add this to the client's MCP server configuration:

```json
{
  "mcpServers": {
    "mcp-score": {
      "command": "mcp-score",
      "args": ["serve"]
    }
  }
}
```

No API key or environment variables are required. Auditing lists the target
server's tools; it never invokes them. Note that `score_server` starts the
command it is given, exactly like the CLI — only point it at servers trusted
enough to run.
