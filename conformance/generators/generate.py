# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Rewrite every generated vector file under conformance/vectors/.

Usage: python -I conformance/generators/generate.py [--out DIR]
Standard library only; deterministic; no network; does not import fiscalclock.
"""

from __future__ import annotations

import argparse
import importlib
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from vectorlib import GROUPS, write_all  # noqa: E402

# Generators that run on their own: pandas_vectors.py needs pandas, which this
# script does not install (see README.md).
SEPARATE = {"pandas_vectors"}

DEFAULT_OUT = HERE.parent / "vectors"


def build() -> dict[str, list[dict]]:
    """Every vector, from each `*_vectors.py` module's `OUTPUTS`.

    A new generator needs no change here: it defines `OUTPUTS`, a dict from
    folder name to a function returning that folder's vectors.
    """
    groups: dict[str, list[dict]] = {group: [] for group in GROUPS}
    for path in sorted(HERE.glob("*_vectors.py")):
        if path.stem in SEPARATE:
            continue
        outputs = getattr(importlib.import_module(path.stem), "OUTPUTS", None)
        if not outputs:
            sys.exit(f"{path.name} defines no OUTPUTS; see conformance/generators/README.md")
        for group, make in outputs.items():
            if group not in groups:
                sys.exit(f"{path.name}: unknown vector folder {group!r}; expected one of {', '.join(GROUPS)}")
            groups[group] += make()
    return groups


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args(argv)
    groups = build()
    written = write_all(args.out, groups)
    for group, vectors in groups.items():
        print(f"{group}: {len(vectors)} files, {sum(len(v['cases']) for v in vectors)} cases")
    print(f"wrote {len(written)} files to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
