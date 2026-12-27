# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Writes the C package for one platform: the header, the shared and static
library, the README and the licences in one zip, with fixed dates so that the
same files give the same bytes.

Standard library only. Run with
``python -I crates/ffi/package.py <target> <library folder> <output folder>``.
"""

import re
import sys
import zipfile
from pathlib import Path

FFI = Path(__file__).resolve().parent
ROOT = FFI.parents[1]


def libraries(target):
    if "windows" in target:
        # The DLL, its import library and the static library.
        return ["fiscalclock.dll", "fiscalclock.dll.lib", "fiscalclock.lib"]
    return ["libfiscalclock." + ("dylib" if "apple" in target else "so"), "libfiscalclock.a"]


def main():
    target, lib, out = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
    version = re.search(r'^version = "([^"]+)"', (FFI / "Cargo.toml").read_text(encoding="utf-8"), re.M)[1]
    name = f"fiscalclock-c-{version}-{target}"
    files = {
        "LICENSE-APACHE": ROOT / "LICENSE-APACHE",
        "LICENSE-MIT": ROOT / "LICENSE-MIT",
        "README.md": FFI / "README.md",
        "include/fiscalclock.h": FFI / "include" / "fiscalclock.h",
        **{f"lib/{file}": lib / file for file in libraries(target)},
    }
    out.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out / f"{name}.zip", "w", zipfile.ZIP_DEFLATED) as package:
        for path, source in files.items():
            entry = zipfile.ZipInfo(f"{name}/{path}")  # dated 1980-01-01
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.create_system = 3  # Unix, whose permission bits follow
            entry.external_attr = 0o100644 << 16
            package.writestr(entry, source.read_bytes())
    print(out / f"{name}.zip")


if __name__ == "__main__":
    main()
