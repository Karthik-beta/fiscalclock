# fiscalclock-cli

The `fiscalclock` command: runs any operation of [fiscalclock](https://github.com/Karthik-beta/fiscalclock), the fiscal calendar engine, on a JSON calendar definition, and exports the date dimension as CSV, Parquet or SQL `INSERT` statements. Its output is the core's JSON, byte for byte the same as the Rust, Python and JavaScript libraries return. [ADR-0044](https://github.com/Karthik-beta/fiscalclock/wiki/ADR-0044-command-line-interface-and-export-formats) records the design.

```sh
cargo install fiscalclock-cli --locked
fiscalclock locate --definition calendar.json --args '{"date":"2024-02-04"}'
fiscalclock dimension --definition calendar.json --start 2024-02-04 --end-exclusive 2025-02-02 --format csv > days.csv
```

It needs Rust 1.88 or later, which its `parquet` dependency needs. Each GitHub release from 0.4.0 also carries prebuilt binaries for Linux x86_64 and arm64, macOS arm64 and Windows x86_64. Its version always equals the version of the `fiscalclock` crate it is built with.

The [guide to the command-line interface](https://github.com/Karthik-beta/fiscalclock/blob/main/docs/cli.md) covers the options, exit codes and export formats, with tested examples.

This folder will also hold the Model Context Protocol (MCP) server, planned for version 0.5, which will run through the npm and PyPI packages so that agents need no separate install ([Roadmap](https://github.com/Karthik-beta/fiscalclock/wiki/Roadmap)).

## Licence

MIT OR Apache-2.0, at your option.
