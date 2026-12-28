# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Fails unless two builds of a package are identical, and names the first file inside that differs.

``cmp`` says only that two packages differ. This reads zip files (wheels, NuGet
packages) and gzipped tar files (sdists, npm packages). Standard library only.
Run with ``python -I scripts/same_files.py <package> <rebuilt package>``.
"""

import io
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path


def members(path):
    """The files in an archive and their bytes, in order; none when it is not an archive."""
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            return {name: archive.read(name) for name in archive.namelist()}
    if tarfile.is_tarfile(path):
        with tarfile.open(path) as archive:
            return {entry.name: archive.extractfile(entry).read() for entry in archive if entry.isfile()}
    return {}


def first_byte(one, two):
    return next((n for n, (a, b) in enumerate(zip(one, two), 1) if a != b), min(len(one), len(two)) + 1)


def difference(one, two):
    """None when the files are identical, or else a sentence."""
    if one.read_bytes() == two.read_bytes():
        return None
    first, second = members(one), members(two)
    for name in [*first, *(name for name in second if name not in first)]:
        if name not in first or name not in second:
            return f"first file that differs: {name} (only in {one if name in first else two})"
        if first[name] != second[name]:
            return (f"first file that differs: {name} (byte {first_byte(first[name], second[name])}; "
                    f"{len(first[name])} and {len(second[name])} bytes)")
    where = f"byte {first_byte(one.read_bytes(), two.read_bytes())}"
    return f"every file inside is equal; the archives differ at {where}" if first else f"they differ at {where}"


def self_test():
    with tempfile.TemporaryDirectory() as folder:
        def package(name, files, stamp=(2026, 1, 1, 0, 0, 0)):
            path = Path(folder) / name
            with zipfile.ZipFile(path, "w") as archive:
                for member, data in files.items():
                    archive.writestr(zipfile.ZipInfo(member, stamp), data)
            return path

        def tarball(name, data):
            path = Path(folder) / name
            with tarfile.open(path, "w:gz") as archive:
                entry = tarfile.TarInfo("package/a.js")
                entry.size = len(data)
                archive.addfile(entry, io.BytesIO(data))
            return path

        one = package("1.whl", {"a.py": b"same", "b.pyd": b"xyz"})
        assert difference(one, package("2.whl", {"a.py": b"same", "b.pyd": b"xyz"})) is None
        assert "b.pyd (byte 2; 3 and 3 bytes)" in difference(one, package("3.whl", {"a.py": b"same", "b.pyd": b"xQz"}))
        assert "b.pyd (only in" in difference(one, package("4.whl", {"a.py": b"same"}))
        assert "every file inside is equal" in difference(one, package("5.whl", {"a.py": b"same", "b.pyd": b"xyz"}, (2025, 1, 1, 0, 0, 0)))
        assert "package/a.js (byte 3;" in difference(tarball("1.tgz", b"abc"), tarball("2.tgz", b"abd"))
        plain = [Path(folder) / name for name in ("a", "b")]
        for path, data in zip(plain, (b"abc", b"abcd")):
            path.write_bytes(data)
        assert difference(*plain) == "they differ at byte 4"
    print("self-test passed")


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        self_test()
    else:
        one, two = map(Path, sys.argv[1:])
        if found := difference(one, two):
            sys.exit(f"{one} {two} differ\n{found}")
