# fiscalclock-cli

The `fiscalclock` command: runs any operation of [fiscalclock](https://github.com/Karthik-beta/fiscalclock), the fiscal calendar engine, on a JSON calendar definition, and exports the date dimension as CSV, Parquet or SQL `INSERT` statements. Its output is the core's JSON, byte for byte the same as the Rust, Python and JavaScript libraries return. [ADR-0044](https://github.com/Karthik-beta/fiscalclock/wiki/ADR-0044-command-line-interface-and-export-formats) records the design.

```sh
cargo install fiscalclock-cli --locked
fiscalclock locate --definition calendar.json --args '{"date":"2024-02-04"}'
fiscalclock dimension --definition calendar.json --start 2024-02-04 --end-exclusive 2025-02-02 --format csv > days.csv
```

It needs Rust 1.85 or later. Each GitHub release from 0.4.0 also carries prebuilt binaries for Linux x86_64 and arm64, macOS arm64 and Windows x86_64. Its version always equals the version of the `fiscalclock` crate it is built with.

The guide `docs/cli.md`, in the repository's [documentation folder](https://github.com/Karthik-beta/fiscalclock/tree/main/docs), covers the options, exit codes and export formats, with tested examples.

The Model Context Protocol (MCP) server for AI agents is not part of this crate. From version 0.5.0 it ships in the npm and PyPI packages, as [ADR-0013](https://github.com/Karthik-beta/fiscalclock/wiki/ADR-0013-mcp-server-in-npm-and-pypi-packages) decides.

## Licence

MIT OR Apache-2.0, at your option.
