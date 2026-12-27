# MCP server

`fiscalclock-mcp` lets an AI agent validate a fiscal calendar and look up its dates and periods. It speaks the [Model Context Protocol](https://modelcontextprotocol.io/) (MCP) over standard input and output, and it ships in the Python and npm packages from version 0.5.0. Both give identical replies, computed by the same Rust core as the libraries.

It runs on your machine and opens no network connection. It keeps no state: the agent passes the calendar definition to every call.

## Run it

With [uv](https://docs.astral.sh/uv/) or Node.js 22 or later, your client can start it without a separate install:

```sh
uvx --from fiscalclock fiscalclock-mcp
npx -y -p fiscalclock fiscalclock-mcp
```

`pip install fiscalclock` and `npm install fiscalclock` also add the `fiscalclock-mcp` command. To fix the version, write `fiscalclock==<version>` for `uvx` or `fiscalclock@<version>` for `npx`.

## Set up a client

The examples use `uvx`. For Node.js, use the command `npx` with the arguments `-y`, `-p`, `fiscalclock`, `fiscalclock-mcp`. Each client's own page, checked on 23 Dec 2026, is linked.

**[Claude Code](https://code.claude.com/docs/en/mcp)**

```sh
claude mcp add --transport stdio fiscalclock -- uvx --from fiscalclock fiscalclock-mcp
```

**[Codex](https://developers.openai.com/codex/mcp)**

```sh
codex mcp add fiscalclock -- uvx --from fiscalclock fiscalclock-mcp
```

**Clients with a JSON file** take this entry:

```json
{
  "mcpServers": {
    "fiscalclock": {
      "command": "uvx",
      "args": ["--from", "fiscalclock", "fiscalclock-mcp"]
    }
  }
}
```

| Client | File |
| --- | --- |
| [Claude Desktop](https://modelcontextprotocol.io/docs/develop/connect-local-servers) | `claude_desktop_config.json`, opened from Settings, Developer, "Edit Config" |
| [Cursor](https://cursor.com/docs/mcp) (the link opens Grok Build's documentation) | `.cursor/mcp.json` in a project, or `~/.cursor/mcp.json` |
| [Gemini CLI](https://geminicli.com/docs/tools/mcp-server/) | `.gemini/settings.json` in a project, or `~/.gemini/settings.json` |
| [VS Code](https://code.visualstudio.com/docs/agents/reference/mcp-configuration), Copilot harness | `.mcp.json` in a workspace, or `~/.copilot/mcp-config.json`. Add `"type": "stdio"` and `"tools": ["*"]` to the entry. |

## Tools

Every tool is read-only and returns the same result for the same arguments.

| Tool | Arguments besides `definition` | Result |
| --- | --- | --- |
| `validate_calendar` | none | `calendar_id` and the canonical definition |
| `describe_calendar` | optional `from` and `to`: fiscal year numbers | `description`, one paragraph of English to confirm, and `years`: the dates of those years |
| `infer_calendar` | `year_ends` and optional `quarter_ends`, without a `definition` | `candidates`: the definitions that give all the dates, with the values the dates cannot decide |
| `locate_dates` | `dates`: 1 to 100 dates | `locations`: for each date, its year, quarter, period and week, and its position in each |
| `get_period` | `label`, or `level`, `year` and `index` | `period`, and `labels`: its label in every naming scheme that has one |
| `list_periods` | `level`, `start`, `end_exclusive` | `periods`: every one that shares a day with the range |

`infer_calendar` tries a [stated set of shapes](../spec/api-v1.md#infer), so an empty list does not mean that no calendar fits.

`definition` is a JSON object in the [definition format](../spec/definition-v1.md). Dates are `YYYY-MM-DD`. Periods and locations are the objects in the [API spec](../spec/api-v1.md). `start` is the first day of an interval, and `end_exclusive` the day after its last.

A request that fails returns the library's errors as a tool error, each with a stable `code` and the `path` of the bad value, so the agent can correct it. A label with more than one reading returns `AMBIGUOUS_LABEL` with every candidate.

## Limits and protocol versions

- A message can be up to 1 MiB (1,048,576 bytes), and so can a result. A result travels twice, as structured content and as the same JSON in text.
- The server supports MCP revision [2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28), the latest as of 23 Dec 2026, and clients that open with `initialize` under 2025-11-25 or 2025-06-18.
- It offers tools only: no resources, prompts or subscriptions.
- It exits when its standard input closes.

[ADR-0013](https://github.com/Karthik-beta/fiscalclock/wiki/ADR-0013-mcp-server-in-npm-and-pypi-packages) records why the server ships in the two packages.
