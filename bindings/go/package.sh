#!/usr/bin/env bash
# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
# Writes fiscalclock-go-<version>.tar.gz into the folder named by its argument:
# the files that fiscalclock-go would publish (ADR-0059, proposed). build.yml
# runs it twice and compares the two files. Needs Rust with the
# wasm32-unknown-unknown target, Go and GNU tar.
set -euo pipefail

# Go's checksum database verifies the download of this version.
WASM2GO_VERSION="0.5.0"

mkdir -p "$1"
out=$(cd "$1" && pwd)
cd "$(dirname "$0")/../.."
version=$(sed -n 's/^version = "\(.*\)"$/\1/p' cli/Cargo.toml)
package=$(mktemp -d)

cargo build --release --locked -p fiscalclock-ffi --target wasm32-unknown-unknown
mkdir -p "$package/internal/core"
# Not calendar_test.go and typecheck/, which need this repository.
for file in calendar.go errors.go module.go types.go example_test.go go.mod README.md LICENSE-MIT LICENSE-APACHE internal/core/doc.go; do
  cp "bindings/go/$file" "$package/$file"
done
go run "github.com/ncruces/wasm2go@v$WASM2GO_VERSION" -pkg core -o "$package/internal/core/core.go" \
  "${CARGO_TARGET_DIR:-target}/wasm32-unknown-unknown/release/fiscalclock.wasm"
# core.go holds helper code from wasm2go, so its licence goes with it.
cp "$(go env GOMODCACHE)/github.com/ncruces/wasm2go@v$WASM2GO_VERSION/LICENSE" "$package/internal/core/LICENSE-wasm2go"

# The same bytes for the same files: the commit's time, and no owner or umask.
tar --sort=name --mtime="@$(git log -1 --format=%ct)" --owner=0 --group=0 --numeric-owner --mode='u=rwX,go=rX' \
  -C "$package" -c . | gzip -n > "$out/fiscalclock-go-$version.tar.gz"
rm -rf "$package"
