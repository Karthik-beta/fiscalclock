# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Fail unless every built package has exactly the expected files and its whole README.

``python -I scripts/check_packages.py <folder>`` checks the crates, wheels, sdist, npm tarball,
NuGet package and Go package in the folder. The release workflow runs it before it signs or publishes anything. Without a folder it
checks only the READMEs in the repository and tests itself. A change that adds or removes a packaged
file updates the lists below, so that the change is reviewed.
"""

import email
import io
import re
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LICENCES = {"LICENSE-APACHE", "LICENSE-MIT"}
CRATE = {".cargo_vcs_info.json", "Cargo.lock", "Cargo.toml", "Cargo.toml.orig", "README.md", "src/", *LICENCES}
PYTHON = {"__init__.py", "_arrow.py", "_fiscalclock.pyi", "_mcp.py", "compat/__init__.py", "compat/fiscalyear.py",
          "definition-v1.schema.json", "pandas.py", "polars.py", "py.typed"}
# File name pattern, the README it carries, the file that holds it, and every file in the package.
# A folder of source files counts as one entry, such as "src/". It may hold only the kinds of file in SOURCE,
# and no tests.
SOURCE = re.compile(r"^(?!.*/tests/).*(\.(rs|toml|md)|/LICENSE-(APACHE|MIT))$")
PACKAGES = [
    ("fiscalclock-[0-9]*.crate", "crates/core/README.md", "README.md", CRATE),
    ("fiscalclock-cli-[0-9]*.crate", "cli/README.md", "README.md", CRATE),
    ("fiscalclock-[0-9]*.tgz", "bindings/js/README.md", "README.md", {
        "README.md", "package.json", "definition-v1.schema.json", "dist/fiscalclock.cdx.json", *LICENCES,
        *(f"dist/{name}{end}" for name in ("index", "mcp", "node", "web") for end in (".js", ".d.ts")),
        *(f"dist/wasm/fiscalclock_wasm{end}" for end in (".js", ".d.ts", "_bg.wasm", "_bg.wasm.d.ts"))}),
    ("fiscalclock-[0-9]*.tar.gz", "bindings/python/README.md", "PKG-INFO", {
        "PKG-INFO", "README.md", "Cargo.lock", "Cargo.toml", "pyproject.toml", "bindings/", "crates/", *LICENCES,
        *(f"python/fiscalclock/{name}" for name in PYTHON)}),
    ("fiscalclock-[0-9]*.whl", "bindings/python/README.md", "dist-info/METADATA", {
        "fiscalclock/_fiscalclock.<binary>", *(f"fiscalclock/{name}" for name in PYTHON),
        *(f"dist-info/{name}" for name in ("METADATA", "RECORD", "WHEEL", "entry_points.txt",
                                           "sboms/fiscalclock-python.cyclonedx.json")),
        *(f"dist-info/licenses/{name}" for name in LICENCES)}),
    ("Fiscalclock.[0-9]*.nupkg", "bindings/dotnet/README.md", "README.md", {
        "README.md", "Fiscalclock.nuspec", "[Content_Types].xml", "_rels/.rels", *LICENCES,
        "package/services/metadata/core-properties/<id>.psmdcp",
        "lib/net10.0/Fiscalclock.dll", "lib/net10.0/Fiscalclock.xml",
        *(f"runtimes/{name}" for name in ("linux-arm64/native/libfiscalclock_native.so",
                                          "linux-x64/native/libfiscalclock_native.so",
                                          "osx-arm64/native/libfiscalclock_native.dylib",
                                          "win-x64/native/fiscalclock_native.dll"))}),
    # ADR-0059. core.go is the core translated to Go, with helper code from wasm2go.
    ("fiscalclock-go-[0-9]*.tar.gz", "bindings/go/README.md", "README.md", {
        "README.md", "go.mod", "calendar.go", "errors.go", "module.go", "types.go", "example_test.go", *LICENCES,
        *(f"internal/core/{name}" for name in ("doc.go", "core.go", "LICENSE-wasm2go"))}),
]


def files_in(package: Path) -> dict[str, bytes]:
    """Every file in a package by its path, without the version or platform in the path."""
    if package.suffix in (".whl", ".nupkg"):
        with zipfile.ZipFile(package) as z:
            files = {n: z.read(n) for n in z.namelist() if not n.endswith("/")}
        # musllinux wheels carry a copy of libgcc, whose name has a hash.
        files = {n: data for n, data in files.items() if not n.startswith("fiscalclock.libs/")}
        files = {re.sub(r"^fiscalclock-[^/]*\.dist-info/", "dist-info/", n): data for n, data in files.items()}
        files = {re.sub(r"[^/]+\.psmdcp$", "<id>.psmdcp", n): data for n, data in files.items()}
        return {re.sub(r"(/_fiscalclock)\.[^/]*(so|pyd)$", r"\1.<binary>", n): data for n, data in files.items()}
    with tarfile.open(package) as t:
        return {m.name.split("/", 1)[1]: t.extractfile(m).read() for m in t.getmembers() if m.isfile()}


def text(data: bytes) -> str:
    return data.decode("utf-8").replace("\r\n", "\n").strip()


def readme_problems(root: Path = ROOT) -> list[str]:
    out = []
    for source in dict.fromkeys(package[1] for package in PACKAGES):
        readme = text((root / source).read_bytes()) if (root / source).is_file() else ""
        if not readme.startswith("# ") or "\n## " not in readme:
            out.append(f"{source} is missing, empty or cut short: it needs a title and sections")
    return out


def package_problems(folder: Path, root: Path = ROOT) -> list[str]:
    out = []
    for pattern, source, holder, expected in PACKAGES:
        packages = sorted(folder.glob(pattern))
        if not packages:
            out.append(f"no {pattern} in {folder}")
        for package in packages:
            files = files_in(package)
            folders = tuple(e for e in expected if e.endswith("/"))
            found = {next((f for f in folders if n.startswith(f) and SOURCE.search(n)), n) for n in files}
            out += [f"{package.name}: {n} is missing" for n in sorted(expected - found)]
            out += [f"{package.name}: {n} is not expected" for n in sorted(found - expected)]
            out += [f"{package.name}: {n} is empty" for n, data in sorted(files.items())
                    if n in expected and not data.strip() and not n.endswith("py.typed")]
            readme = files.get(holder, b"")
            if holder != "README.md":
                # PyPI shows the text below the metadata's headers.
                readme = email.message_from_bytes(readme).get_payload(decode=True)
            if text(readme) != text((root / source).read_bytes()):
                out.append(f"{package.name}: its README is not {source}")
    # go.mod states no version, so only the file's name can: it must be the crate's.
    crates = [p.name.removeprefix("fiscalclock-").removesuffix(".crate") for p in folder.glob("fiscalclock-[0-9]*.crate")]
    for package in sorted(folder.glob("fiscalclock-go-*.tar.gz")):
        version = package.name.removeprefix("fiscalclock-go-").removesuffix(".tar.gz")
        if crates and version not in crates:
            out.append(f"{package.name}: its version is not {crates[0]}, the version of the crate")
    return out


def self_test() -> None:
    """Small packages with every file pass, and each kind of loss is reported."""
    with tempfile.TemporaryDirectory() as tmp:
        root, built = Path(tmp, "repo"), Path(tmp, "built")
        built.mkdir()

        def build(pattern, source, holder, expected, **change):
            readme = f"# {source} é\n\n## Install\n"
            (root / source).parent.mkdir(parents=True, exist_ok=True)
            (root / source).write_text(readme, encoding="utf-8")
            files = {n + "lib.rs" if n.endswith("/") else n: "x" for n in expected}
            files[holder] = readme if holder == "README.md" else f"Name: fiscalclock\n\n{readme}"
            files = {n: data for n, data in {**files, **change.get("files", {})}.items() if data is not None}
            package = built / pattern.replace("[0-9]*", "1")
            if package.suffix in (".whl", ".nupkg"):
                with zipfile.ZipFile(package, "w") as z:
                    for name, data in files.items():
                        name = name.replace("<binary>", "abi3.so").replace("dist-info/", "fiscalclock-1.dist-info/", 1)
                        z.writestr(name, data)
            else:
                with tarfile.open(package, "w:gz") as t:
                    for name, data in files.items():
                        info = tarfile.TarInfo(f"package/{name}")
                        info.size = len(data.encode())
                        t.addfile(info, io.BytesIO(data.encode()))

        for package in PACKAGES:
            build(*package)
        assert readme_problems(root) + package_problems(built, root) == []
        for package in PACKAGES:
            name, holder = package[0].replace("[0-9]*", "1"), package[2]
            wrong = f"{name}: its README is not {package[1]}"
            build(*package, files={holder: None})
            assert package_problems(built, root) == [f"{name}: {holder} is missing", wrong]
            build(*package, files={holder: ""})
            assert package_problems(built, root) == [f"{name}: {holder} is empty", wrong]
            build(*package, files={holder: "# Another README"})
            assert package_problems(built, root) == [wrong]
            build(*package, files={"extra.txt": "x"})
            assert package_problems(built, root) == [f"{name}: extra.txt is not expected"]
            for folder in (n for n in package[3] if n.endswith("/")):
                build(*package, files={f"{folder}sbom1.json": "{}"})
                assert package_problems(built, root) == [f"{name}: {folder}sbom1.json is not expected"]
                build(*package, files={f"{folder}tests/api.rs": "x"})
                assert package_problems(built, root) == [f"{name}: {folder}tests/api.rs is not expected"]
            build(*package)
        # The Go package: the loss of any one file, or of its text, and another version.
        go = PACKAGES[-1]
        for lost in go[3]:
            build(*go, files={lost: None})
            assert f"fiscalclock-go-1.tar.gz: {lost} is missing" in package_problems(built, root), lost
            build(*go, files={lost: ""})
            assert f"fiscalclock-go-1.tar.gz: {lost} is empty" in package_problems(built, root), lost
        build(*go)
        (built / "fiscalclock-go-1.tar.gz").rename(built / "fiscalclock-go-2.tar.gz")
        assert package_problems(built, root) == ["fiscalclock-go-2.tar.gz: its version is not 1, the version of the crate"]
        (built / "fiscalclock-go-2.tar.gz").rename(built / "fiscalclock-go-1.tar.gz")
        (built / "fiscalclock-1.tgz").unlink()
        assert len(package_problems(built, root)) == 1
        (root / "cli/README.md").write_text("", encoding="utf-8")
        assert len(readme_problems(root)) == 1


def main() -> None:
    if len(sys.argv) > 2:
        sys.exit("usage: python -I scripts/check_packages.py [<folder of built packages>]")
    self_test()
    problems = readme_problems() + (package_problems(Path(sys.argv[1])) if len(sys.argv) == 2 else [])
    for problem in problems:
        print(problem)
    if problems:
        sys.exit(1)
    print("every package has its files and its README" if len(sys.argv) == 2 else "every package README is present")


if __name__ == "__main__":
    main()
