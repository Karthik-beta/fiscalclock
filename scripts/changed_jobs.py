# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Names the CI jobs that a change can affect, as a JSON list.

ci.yml's ``changes`` job (through ci_results.py) and docs.yml call it with the event and the commit to
compare HEAD with. A heavy job runs only when a changed file can alter its
result. The decision reads file paths, never the size of the change: one
character in ``crates/core/src`` can change a date.

The first rule in RULES that matches a file decides. A file that no rule names,
a missing base commit and a failed ``git diff`` all run everything. To see what
some files would run: ``python -I scripts/changed_jobs.py --files README.md``.
check.py --changed uses these rules too, and workflows_for for the workflows
whose own ``paths`` filter decides.

Every run first checks the sample changes below, and that ci.yml's jobs are the
ones named here. Standard library only.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# The packages' jobs. identical-output compares the transcript of each binding
# that ran with the ones from rust and mcp, so it never runs without those two.
COMPARE = "rust mcp identical-output"
CORE = f"{COMPARE} cli msrv semver bench behaviour python js c dotnet go fuzz coverage"
VECTORS = f"{COMPARE} cli msrv behaviour python js c dotnet go fuzz coverage verification"
# Every job with a condition. `verification` is docs.yml's evidence and vector
# checks; the others are jobs of ci.yml.
ALL = f"{CORE} deny dbt verification"

RULES = [
    # Markdown that a job reads, then all other Markdown.
    (r"docs/cli\.md", "cli"),  # cli/tests/docs.rs runs its examples
    (r"bindings/js/README\.md", "js"),  # counts toward the npm size budget
    (r"research/.*", "verification"),
    (r"website/src/content/docs/start-here/compared\.mdx", "verification"),  # check_quotes.py reads it
    (r".*\.mdx?", ""),
    # The website, the Lean model, design files and text have their own workflows or none.
    (r"website/examples/sql/.*", "cli"),
    (r"(website|formal|design|assets|LICENSES)/.*", ""),
    (r"LICENSE-(MIT|APACHE)|REUSE\.toml|CITATION\.cff|context7\.json|server\.json", ""),
    (r"cspell\.json|project-words\.txt|words/.*\.txt|lychee\.toml|\.editorconfig|\.markdownlint-cli2\.yaml|\.yamllint\.yaml", ""),
    (r"\.github/(ISSUE_TEMPLATE|DISCUSSION_TEMPLATE)/.*|\.github/(CODEOWNERS|dependabot\.yml|scores\.json|zizmor\.yml)", ""),
    # A workflow tests its own changes; ci.yml matches no rule, so it runs everything.
    (r"\.github/workflows/docs\.yml", "verification"),
    (r"\.github/workflows/go\.yml", "go"),  # ci.yml calls it
    (r"\.github/workflows/(?!ci\.yml).*", ""),
    (r"\.github/requirements/(arrow|hypothesis|maturin|mypy|pandas|pandas-oldest)\.txt", "python"),
    (r"\.github/requirements/dbt\.txt|integrations/dbt/.*", "dbt"),
    (r"integrations/(duckdb|excel|powerbi)/.*|\.github/requirements/fiscalclock\.txt", ""),  # duckdb.yml and bi-trials.yml
    (r"\.cargo/mutants\.toml", ""),
    (r"\.gitignore", "rust"),  # cargo package reads it
    (r"deny\.toml", "deny"),
    # Scripts of other workflows, and those the consistency job always runs.
    (r"scripts/(changelog|check|check_binding_types|check_headers|check_packages|check_scores|check_unsafe|check_versions|flaky|pr|release_notes|same_files|smoke)\.(py|mjs)", ""),
    (r"scripts/(kani|lean)_controls\.py|bindings/python/tests/soak\.py|bindings/js/scripts/soak\.mjs", ""),
    (r"scripts/check_bench\.py", "bench"),
    (r"scripts/behaviour\.py", "behaviour"),
    (r"scripts/check_definition_schema\.py", "verification"),
    (r"scripts/previous_vectors\.py", "rust"),
    # Vectors and examples.
    (r"conformance/(generators|schema)/.*", "verification"),
    (r"conformance/vectors/cited/(nrf-53-week-years|apple-10q-2023-12-30|vishay-10q-quarter-ends)\.json", f"{VECTORS} dbt"),
    (r"conformance/(vectors/.*|cases\.jsonl)", VECTORS),
    (r"docs/examples/.*", "cli bench behaviour python js dbt verification"),
    (r"(.*/)?definition-v1\.schema\.json", "rust python js verification"),
    # Rust. The proofs compile only under Kani, but rustfmt reads them.
    (r"fuzz/.*", "fuzz"),
    (r"(.*/)?Cargo\.(toml|lock)", f"{CORE} deny"),
    (r"crates/core/src/(date|timeline)/(\w+_)?proofs\.rs", "rust"),
    (r"crates/core/tests/(?!conformance\.rs).*", "rust coverage"),
    (r"crates/core/.*", CORE),
    (r"crates/mcp/tests/conformance/.*", "python"),
    (r"crates/mcp/.*", f"{COMPARE} msrv python js fuzz"),
    (r"crates/ffi/.*", f"{COMPARE} msrv c dotnet go"),
    (r"crates/schema/.*", "rust"),
    (r"cli/tests/.*", "rust cli"),
    (r"cli/.*", "rust cli msrv fuzz"),
    (r"bench/arrow\.py", "python"),
    (r"bench/examples/.*", "rust behaviour"),
    (r"bench/.*", "rust bench"),
    (r"bindings/python/.*", f"{COMPARE} python"),
    (r"bindings/js/.*", f"{COMPARE} js"),
    (r"bindings/dotnet/.*", f"{COMPARE} dotnet"),
    (r"bindings/go/.*", "go"),  # go.yml writes its own reference transcript
]


def jobs_for(files):
    """The jobs that these changed files can affect."""
    jobs = set()
    for name in files:
        jobs |= set(next((names for pattern, names in RULES if re.fullmatch(pattern, name)), ALL).split())
    return jobs


def workflows_for(files):
    """The workflows whose pull_request ``paths`` filter these changed files match."""
    names = set()
    for path in sorted((ROOT / ".github/workflows").glob("*.yml")):
        block = re.search(r"^  pull_request:\n((?:    .*\n|\n)*)", path.read_text(encoding="utf-8"), re.M)
        _, paths, filters = block[1].partition("    paths:") if block else ("", "", "")
        for name in files if paths else ():
            matched = False
            for negated, glob in re.findall(r'"(!?)([^"]+)"', filters):  # the last match decides
                pattern = re.escape(glob).replace(r"\*\*/", "(.*/)?").replace(r"\*\*", ".*").replace(r"\*", "[^/]*")
                if re.fullmatch(pattern, name):
                    matched = not negated
            if matched:
                names.add(path.stem)
    return names


def changed(base, *head):
    """The files that differ between base and head, or the working tree without a
    head. None when git cannot tell."""
    if not base:
        return None
    # --no-renames lists a moved file under its old path too.
    diff = subprocess.run(["git", "diff", "--name-only", "--no-renames", "-z", base, *head], cwd=ROOT, capture_output=True)
    return [n for n in diff.stdout.decode().split("\0") if n] if diff.returncode == 0 else None


def self_test():
    for files, want in [
        (["README.md", "changelog.d/a.fixed.md", "project-words.txt", "docs/README.md"], ""),
        (["spec/definition-v1.md", "crates/core/README.md", "bindings/python/README.md"], ""),
        (["website/src/content/docs/index.mdx", "website/package-lock.json"], ""),
        ([".github/ISSUE_TEMPLATE/bug_report.yml", ".github/workflows/kani.yml"], ""),
        (["crates/core/src/date.rs"], CORE),
        (["README.md", "crates/core/src/date.rs"], CORE),
        (["crates/core/src/timeline/proofs.rs", "crates/core/src/timeline/slow_proofs.rs"], "rust"),
        (["crates/core/tests/properties.rs"], "rust coverage"),
        (["crates/core/tests/conformance.rs"], CORE),
        (["bindings/python/tests/test_api.py"], f"{COMPARE} python"),
        (["bindings/dotnet/src/Native.cs"], f"{COMPARE} dotnet"),
        (["bench/examples/behaviour.rs", "scripts/behaviour.py"], "rust behaviour"),
        (["crates/ffi/src/lib.rs"], f"{COMPARE} msrv c dotnet go"),
        (["bindings/go/types.go"], "go"),
        (["integrations/duckdb/Cargo.toml", "integrations/excel/functions.js"], ""),
        (["integrations/dbt/macros/dimension.sql"], "dbt"),
        (["conformance/vectors/oracle/x.json"], VECTORS),
        (["Cargo.lock"], f"{CORE} deny"),
        ([".github/workflows/ci.yml"], ALL),
        (["scripts/changed_jobs.py"], ALL),
        (["README.md", "a-new-file.txt"], ALL),
        (["bindings/a-new-language/src/lib.x"], ALL),
        (["crates-core.rs", "xREADME"], ALL),
    ]:
        assert jobs_for(files) == set(want.split()), (files, sorted(jobs_for(files)))
    # A new workflow may match these files too, so only these names are compared.
    known = {"kani", "lean", "mutants", "release", "website"}
    for files, want in [
        (["README.md", "scripts/check.py", "scripts/pr.py"], set()),
        (["formal/FiscalModel/Dates.lean"], {"lean"}),
        (["docs/examples/a.json"], {"website"}),
        (["crates/core/src/date.rs"], {"kani", "lean", "mutants"}),
        (["crates/core/src/timeline/proofs.rs"], {"kani"}),  # mutants.yml leaves proofs out with "!"
        (["bindings/js/scripts/a/b.mjs"], {"release"}),
        # A file in the Go package starts the release dry run; its tests are not in the package.
        (["bindings/go/types.go"], {"release"}),
        (["bindings/go/package.sh"], {"release"}),
        (["bindings/go/internal/core/doc.go"], {"release"}),
        (["bindings/go/calendar_test.go", "bindings/go/typecheck/wrong.go"], set()),
    ]:
        assert workflows_for(files) & known == want, (files, workflows_for(files))
    # A job added to ci.yml with a condition needs a place in ALL, and every job a place in ci-passed.
    text = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8").split("\njobs:\n", 1)[1]
    parts = re.split(r"^  ([\w-]+):\n", text, flags=re.M)[1:]
    bodies = dict(zip(parts[::2], parts[1::2]))
    conditional = {name for name, body in bodies.items() if f"needs.changes.outputs.jobs), '{name}')" in body}
    assert conditional | {"verification"} == set(ALL.split()), conditional ^ set(ALL.split())
    needs = re.search(r"needs: \[(.*)\]", bodies["ci-passed"])[1].split(", ")
    assert set(needs) == set(bodies) - {"ci-passed", "full-run-issue", "report"}, set(needs) ^ set(bodies)


if __name__ == "__main__":
    self_test()
    event, *rest = sys.argv[1:] or ["--files"]
    if event == "--files":
        jobs = jobs_for(rest)
    else:
        files = changed(rest[0] if rest else "", "HEAD")
        jobs = set(ALL.split()) if files is None else jobs_for(files)
        if event != "pull_request":
            jobs.discard("semver")  # compares with a pull request's base and title
    print(json.dumps(sorted(jobs)))
