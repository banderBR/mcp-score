# MCP Score leaderboard

Generated 2026-12-30 with [MCP Score](https://github.com/banderBR/mcp-score). Scores grade documentation, schema quality, security annotations, and spec compliance — they are not a runtime safety guarantee.

| # | Server | Score | Grade | Docs | Schema | Security | Spec | Tools | Context cost |
|---:|---|---:|:---:|---:|---:|---:|---:|---:|---:|
| 1 | [sequential-thinking (official)](https://github.com/modelcontextprotocol/servers/tree/main/src/sequentialthinking) | 91/100 | A | 24/30 | 22.2/25 | 30/30 | 15/15 | 1 | ~386 tokens |
| 2 | [memory (official)](https://github.com/modelcontextprotocol/servers/tree/main/src/memory) | 89/100 | B | 24/30 | 21.4/25 | 28.5/30 | 15/15 | 9 | ~1322 tokens |
| 3 | [time (official)](https://github.com/modelcontextprotocol/servers/tree/main/src/time) | 89/100 | B | 20/30 | 23.8/25 | 30/30 | 15/15 | 3 | ~375 tokens |
| 4 | [fetch (official)](https://github.com/modelcontextprotocol/servers/tree/main/src/fetch) | 87/100 | B | 24/30 | 22/25 | 26/30 | 15/15 | 1 | ~235 tokens |
| 5 | [filesystem (official)](https://github.com/modelcontextprotocol/servers/tree/main/src/filesystem) | 81/100 | B | 24/30 | 21.4/25 | 21/30 | 15/15 | 18 | ~3188 tokens |
| 6 | [everything (official)](https://github.com/modelcontextprotocol/servers/tree/main/src/everything) | 74/100 | C | 28.9/30 | 21.3/25 | 8.5/30 | 15/15 | 16 | ~2176 tokens |
| 7 | [context7 (Upstash)](https://github.com/upstash/context7) | 73/100 | C | 30/30 | 17/25 | 11/30 | 15/15 | 2 | ~1708 tokens |
| 8 | [git (official)](https://github.com/modelcontextprotocol/servers/tree/main/src/git) | 73/100 | C | 21.6/30 | 17.8/25 | 18.5/30 | 15/15 | 15 | ~1420 tokens |
| 9 | [puppeteer (official)](https://github.com/modelcontextprotocol/servers/tree/main/src/puppeteer) | 73/100 | C | 20.6/30 | 10/25 | 27/30 | 15/15 | 7 | ~406 tokens |
| 10 | [playwright (Microsoft)](https://github.com/microsoft/playwright-mcp) | 69/100 | D | 21.4/30 | 17.4/25 | 15/30 | 15/15 | 25 | ~2959 tokens |
| 11 | [chrome-devtools (Google)](https://github.com/ChromeDevTools/chrome-devtools-mcp) | 66/100 | D | 23.5/30 | 18.1/25 | 9/30 | 15/15 | 38 | ~5841 tokens |
| 12 | [postgres (official)](https://github.com/modelcontextprotocol/servers/tree/main/src/postgres) | 66/100 | D | 12/30 | 10/25 | 29.5/30 | 14/15 | 1 | ~24 tokens |
| 13 | [github (official)](https://github.com/modelcontextprotocol/servers/tree/main/src/github) | 46/100 | F | 20/30 | 10.7/25 | 0/30 | 15/15 | 26 | ~1709 tokens |

## Could not be audited

- **brave-search (official)** — server exited before answering initialize. stderr: Error: BRAVE_API_KEY environment variable is required

Think a score is unfair? Run `mcp-score check` yourself, fix what it flags, and ask for a re-score — that is the point of the tool.
