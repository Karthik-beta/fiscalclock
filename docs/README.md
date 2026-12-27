# Documentation

This folder holds the example calendar definitions in [`examples/`](examples/). [Upgrading from 0.3 to 0.4](upgrading-to-0.4.md) lists the breaking changes in 0.4 and how to update code for them. The website's guides show them and its code examples read them. The user guides are on the documentation site at <https://fiscalclock.karthik.nz>, live as of 3 Nov 2026. Normative rules live in [`spec/`](../spec/), and design documents live on the [wiki](https://github.com/Karthik-beta/fiscalclock/wiki).

[`cli.md`](cli.md) is the guide to the command-line interface, with examples that `cli/tests/docs.rs` runs. [`crates/ffi/README.md`](../crates/ffi/README.md) is the guide for C and C++, [`bindings/dotnet/README.md`](../bindings/dotnet/README.md) the guide for .NET and [`bindings/go/README.md`](../bindings/go/README.md) for Go. [`mcp.md`](mcp.md) is the guide to the MCP server, with the configuration for common clients.

The examples are illustrative. Definitions of real organisations' calendars, each with a cited filing or publication, are conformance vectors in [`conformance/vectors/cited/`](../conformance/vectors/cited/), which the test suite of every package runs.
