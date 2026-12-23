# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Compiles and runs the C ABI's C programs against a built library.

It links tests/replay.c and the example in README.md with the shared and with
the static library, and the example also as C++. The replay writes
``target/transcripts/c.txt``, which must equal the Rust suite's transcript, and
the example must print what README.md says.

Standard library only. The compiler is ``cc``, or ``clang`` on Windows, unless
the CC environment variable names another that takes the same options. Run with
``python -I crates/ffi/tests/c_suite.py [<header folder> <library folder>]``;
the default is the committed header and ``target/release``.
"""

import filecmp
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

FFI = Path(__file__).resolve().parents[1]
ROOT = FFI.parents[1]
WORK = ROOT / "target" / "c-suite"
TRANSCRIPT = ROOT / "target" / "transcripts" / "c.txt"
CFLAGS = ["-Wall", "-Wextra", "-Werror", "-pedantic"]

# How to link each library. The system libraries that the static one needs come
# from `rustc --print native-static-libs`; README.md lists them for users.
if sys.platform == "win32":
    CFLAGS += ["-fms-runtime-lib=dll", "-D_CRT_SECURE_NO_WARNINGS"]
    # clang links the static C runtime by default; the library uses the DLL one.
    RUNTIME = ["-Wl,/nodefaultlib:libcmt", "-lmsvcrt"]
    SHARED = ["{lib}/fiscalclock.dll.lib", *RUNTIME]
    STATIC = ["{lib}/fiscalclock.lib", *RUNTIME, "-lkernel32", "-lntdll", "-luserenv", "-lws2_32", "-ldbghelp",
              "-lsynchronization"]
elif sys.platform == "darwin":
    SHARED = ["{lib}/libfiscalclock.dylib", "-Wl,-rpath,{lib}"]
    STATIC = ["{lib}/libfiscalclock.a"]
else:
    SHARED = ["{lib}/libfiscalclock.so", "-Wl,-rpath,{lib}"]
    STATIC = ["{lib}/libfiscalclock.a", "-lgcc_s", "-lpthread", "-ldl", "-lm"]


def write_cases(path):
    fields = []
    with open(ROOT / "conformance" / "cases.jsonl", encoding="utf-8") as stream:
        for line in stream:
            case = json.loads(line)
            fields += [case[key] for key in ("id", "definition", "op", "args")]
    assert fields and not any("\0" in field for field in fields), "a case holds a NUL, which ends a C string"
    path.write_bytes("".join(field + "\0" for field in fields).encode("utf-8"))


def readme_block(language):
    blocks = re.findall(rf"^```{language}\n(.*?)^```$", (FFI / "README.md").read_text(encoding="utf-8"), re.M | re.S)
    assert len(blocks) == 1, f"README.md must have one {language} block"
    return blocks[0]


def build_and_run(name, language, source, link, include, lib, *args):
    """Compiles ``source``, runs it and returns what it printed."""
    program = WORK / (name + (".exe" if sys.platform == "win32" else ""))
    compiler = shlex.split(os.environ.get("CC", "clang" if sys.platform == "win32" else "cc"))
    command = [*compiler, *language, *CFLAGS, "-I", include, source, "-x", "none", "-o", program,
               *(part.format(lib=lib) for part in link)]
    print("$", shlex.join(map(str, command)), flush=True)
    subprocess.run(command, check=True)
    # Windows finds a DLL through PATH; the other systems use the rpath above.
    env = {**os.environ, "PATH": f"{lib}{os.pathsep}{os.environ['PATH']}"}
    return subprocess.run([program, *args], env=env, check=True, stdout=subprocess.PIPE).stdout.decode("utf-8")


def main():
    include, lib = map(Path, sys.argv[1:]) if len(sys.argv) > 1 else (FFI / "include", ROOT / "target" / "release")
    include, lib = include.resolve(), lib.resolve()
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True)
    TRANSCRIPT.parent.mkdir(parents=True, exist_ok=True)
    cases = WORK / "cases"
    write_cases(cases)
    example = WORK / "example.c"
    example.write_text(readme_block("c"), encoding="utf-8")
    printed = readme_block("text")

    c, cpp = ["-x", "c", "-std=c99"], ["-x", "c++", "-std=c++11"]
    replay = FFI / "tests" / "replay.c"
    static_transcript = WORK / "static.txt"
    print(build_and_run("replay-shared", c, replay, SHARED, include, lib, cases, TRANSCRIPT))
    print(build_and_run("replay-static", c, replay, STATIC, include, lib, cases, static_transcript))
    assert filecmp.cmp(TRANSCRIPT, static_transcript, shallow=False), "the shared and static libraries differ"
    for name, language, link in [("shared", c, SHARED), ("static", c, STATIC), ("cpp", cpp, SHARED)]:
        got = build_and_run(f"example-{name}", language, example, link, include, lib).replace("\r\n", "\n")
        assert got == printed, f"the example printed {got!r}, but README.md says {printed!r}"


if __name__ == "__main__":
    main()
