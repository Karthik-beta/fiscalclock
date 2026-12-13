# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Check every conformance vector's definition against spec/definition-v1.schema.json.

Usage:
    uv run --no-project --with jsonschema==4.26.0 python -I scripts/check_definition_schema.py

A vector's definition is invalid when one of its validate cases expects an error. Then:

- every valid definition, and every example in docs/examples/ that the library accepts, must
  pass the schema;
- every invalid definition with a structural error must fail it. An error is structural unless
  NOT_IN_SCHEMA lists its code, or its code and path, as a rule that JSON Schema cannot express.
  spec/definition-v1.md (JSON Schema) lists the same rules.

Exits 1 and names each vector that breaks a rule.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

JSONSCHEMA_VERSION = "4.26.0"
ROOT = Path(__file__).resolve().parents[1]

# Codes that need more than one field, the whole timeline or the template grammar.
CROSS_FIELD = {
    "UNSUPPORTED_COMBINATION", "WEEKS_SUM_MISMATCH", "QUARTERS_SUM_MISMATCH", "EXTRA_WEEK_MISSING",
    "EXTRA_WEEK_OUT_OF_RANGE", "SHORT_MONTH_POLICY_MISSING", "SUBDIVISION_YEAR_MISMATCH",
    "TABLE_NOT_INCREASING", "STUB_WITHOUT_FIXED_YEAR", "STUB_OUT_OF_BOUNDS", "RULE_CONFLICT",
    "DEFAULT_SCHEME_MISSING", "INVALID_TEMPLATE", "CENTURY_PIVOT_MISSING", "YEAR_NUMBER_COLLISION",
    "MAJORITY_TIE", "EXCEPTIONS_OVERLAP", "CHANGE_NOT_ON_BOUNDARY",
}
# (code, path pattern) of the rules within a structural code that the schema cannot express.
NOT_IN_SCHEMA = [
    # stub is required in a fixed_date year only: it depends on the year block.
    ("MISSING_FIELD", r"subdivision\.stub$"),
    # short_month is invalid when start.day is 28 or less.
    ("INVALID_VALUE", r"year\.short_month$"),
    # A date that has the YYYY-MM-DD form but does not exist or is outside the supported range,
    # and a transition that starts on or after its entry's from. structural() checks the form.
    ("INVALID_VALUE", r"(history\[\d+\]\.from|transition\.start|boundaries\[\d+\])$"),
    # Era names unique, first_year from year_one and increasing.
    ("INVALID_VALUE", r"eras\.list\[\d+\]\.(name|first_year)$"),
]


# The form the schema accepts: months 01-12, days 01-31. 2025-02-29 has it; 2023-13-01 does not.
DATE_FORM = re.compile(r"[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])")


def value_at(definition, path: str):
    """The value at an error path such as exceptions.history[0].from, or None."""
    for part in re.findall(r"[^.\[\]]+|\[\d+\]", path):
        try:
            definition = definition[int(part[1:-1])] if part.startswith("[") else definition[part]
        except (KeyError, IndexError, TypeError):
            return None
    return definition


def structural(error: dict, definition) -> bool:
    if error["code"] in CROSS_FIELD:
        return False
    for code, pattern in NOT_IN_SCHEMA:
        if code == error["code"] and re.search(pattern, error["path"]):
            if "boundaries" in pattern:
                # Only a date in the right form escapes the schema; a malformed one must fail it.
                value = value_at(definition, error["path"])
                return not (isinstance(value, str) and DATE_FORM.fullmatch(value))
            return False
    return True


def expected_errors(vector: dict) -> list[dict] | None:
    """The errors a validate case expects, or None when the definition is valid."""
    for case in vector["cases"]:
        if case["op"] == "validate" and "expect_error" in case:
            errors = case["expect_error"]
            return errors if isinstance(errors, list) else [errors]
    return None


def main() -> int:
    schema = json.loads((ROOT / "spec" / "definition-v1.schema.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    problems, counts = [], {"valid": 0, "rejected": 0, "not expressible": 0}
    for path in sorted((ROOT / "conformance" / "vectors").rglob("*.json")):
        vector = json.loads(path.read_text(encoding="utf-8"))
        name = path.relative_to(ROOT).as_posix()
        passes = validator.is_valid(vector["definition"])
        errors = expected_errors(vector)
        if errors is None:
            counts["valid"] += 1
            if not passes:
                first = next(validator.iter_errors(vector["definition"]))
                problems.append(f"{name}: valid definition fails the schema at {first.json_path}: {first.message}")
        elif any(structural(e, vector["definition"]) for e in errors):
            counts["rejected"] += 1
            if passes:
                problems.append(f"{name}: structural error {errors[0]['code']} at {errors[0]['path']!r} passes the schema")
        else:
            counts["not expressible"] += 1
    # missing-choices.json leaves out required fields on purpose; the others must pass.
    for path in sorted((ROOT / "docs" / "examples").glob("*.json")):
        definition = json.loads(path.read_text(encoding="utf-8"))
        if validator.is_valid(definition) == (path.name == "missing-choices.json"):
            problems.append(f"{path.relative_to(ROOT).as_posix()}: unexpected schema result")
    for problem in problems:
        print(problem)
    print(f"{counts['valid']} valid definitions pass, {counts['rejected']} with a structural error fail, "
          f"{counts['not expressible']} with only errors the schema cannot express not checked; "
          f"{len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
