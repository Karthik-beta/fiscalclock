---
name: fiscalclock
description: Compute fiscal years, quarters, periods and weeks (fixed-date, 4-4-5, 4-5-4, 52/53-week and transition years) with the fiscalclock library in Python, JavaScript or Rust. Use when code must find the fiscal period of a date, the bounds of a fiscal quarter, a 53-week year, format and parse labels such as "Q4 FY2023", or write or check a fiscalclock calendar definition.
---

# Use fiscalclock from a coding agent

This guide is for a coding agent working in a project that uses fiscalclock, and for the person checking its work. It describes fiscalclock 0.7.0. It is also an [Agent Skill](https://github.com/Karthik-beta/fiscalclock/blob/main/skills/fiscalclock/SKILL.md); the [README](https://github.com/Karthik-beta/fiscalclock#readme) says how a person adds it.

fiscalclock computes fiscal calendars from a JSON definition. One Rust core backs the Rust crate, the Python package and the npm package, and all three return the same JSON for the same input.

## Packages

This guide assumes the project already depends on fiscalclock. If it does not, ask the user before adding a dependency. The packages are all named `fiscalclock`:

- Python 3.10 or later: on [PyPI](https://pypi.org/project/fiscalclock/)
- Node.js 22 or later, or a browser: on [npm](https://www.npmjs.com/package/fiscalclock)
- Rust 1.85 or later: on [crates.io](https://crates.io/crates/fiscalclock)

The Python and npm packages also include an [MCP server](https://github.com/Karthik-beta/fiscalclock/blob/main/docs/mcp.md), for an agent that looks up dates without writing code.

## 1. Get the definition, never guess it

There are no built-in or named calendars. A company's name, industry or country does not tell you its calendar.

- Look for a definition already in the project.
- Otherwise ask the user for the organisation's own statement of its calendar (an annual report, a filing, a finance policy), or find one and cite it. Record the source next to the definition.
- If you have only the organisation's year ends, `infer` lists the definitions that fit them and the fields they leave open. Its candidates are a starting point to check against a source, not an answer.
- If the source does not settle a choice, ask. The format gives organisation-specific choices no defaults, such as `naming.schemes.<name>.year_number` (does "FY2024" mean the year that starts or ends in 2024?) and, for week-based years, `subdivision.extra_week`.
- Do not copy an example definition as the organisation's calendar. The two below are illustrative.

A fiscal year that starts on 1 April:

```json
{
  "spec_version": 1,
  "year": { "type": "fixed_date", "start": { "month": 4, "day": 1 } },
  "week": { "starts_on": "monday", "numbering": "contains_start" },
  "subdivision": { "type": "calendar_months", "month_start_day": 1, "quarters": [3, 3, 3, 3] },
  "naming": {
    "default": "fy",
    "schemes": {
      "fy": {
        "year_number": "start",
        "templates": { "year": "FY {yyyy}-{yy_next}", "quarter": "Q{q} FY {yyyy}-{yy_next}" }
      }
    }
  }
}
```

A 52/53-week retail year (4-5-4), saved as `retail-4-5-4.json` for the examples below:

```json
{
  "spec_version": 1,
  "year": {
    "type": "week_based",
    "anchor": { "edge": "end", "month": 1, "day": "last", "rule": "nearest" }
  },
  "week": { "starts_on": "sunday", "numbering": "contains_start" },
  "subdivision": {
    "type": "week_pattern",
    "periods": [4, 5, 4, 4, 5, 4, 4, 5, 4, 4, 5, 4],
    "quarters": [3, 3, 3, 3],
    "extra_week": { "period": 12 }
  },
  "naming": {
    "default": "nrf",
    "schemes": {
      "nrf": {
        "year_number": "start",
        "templates": {
          "year": "FY{yyyy}",
          "quarter": "FY{yyyy} Q{q}",
          "period": "FY{yyyy} P{pp}",
          "week": "FY{yyyy} W{ww}"
        }
      }
    }
  }
}
```

The [definition format](https://github.com/Karthik-beta/fiscalclock/blob/main/spec/definition-v1.md) describes every field. Both packages include its JSON Schema, `definition-v1.schema.json`.

## 2. Validate it

`validate` returns every error it finds and does not raise for an invalid definition. A definition can pass the JSON Schema and still fail `validate`. This one is run on a definition that leaves out two choices:

```python
from pathlib import Path

from fiscalclock import validate

result = validate(Path("missing-choices.json").read_text(encoding="utf-8"))
for error in result["errors"]:
    print(error["path"], error["code"])
```

```text
naming.schemes.nrf.year_number MISSING_FIELD
subdivision.extra_week EXTRA_WEEK_MISSING
```

## 3. Confirm it with the user

A valid definition can still describe the wrong calendar. Before you rely on it, show the user real dates computed from it and ask them to compare these with the organisation's published period end dates. Include a year with 53 weeks if the calendar has them. `cal.describe()` also gives the whole definition as one paragraph of English, in `description`, for the user to confirm.

If the project already stores period labels or numbers with their start and end dates, `cal.check(rows, ends)` returns each row's status, with the expected bounds of every row that differs. State whether the stored ends are `"inclusive"` or `"exclusive"`: there is no default ([API spec](https://github.com/Karthik-beta/fiscalclock/blob/main/spec/api-v1.md)).

```python
from pathlib import Path

from fiscalclock import FiscalCalendar

cal = FiscalCalendar(Path("retail-4-5-4.json").read_text(encoding="utf-8"))

quarters = cal.children(cal.period("year", 2023), "quarter")
for quarter in quarters:
    print(quarter.start, quarter.end_exclusive, quarter.days)

print(all(a.end_exclusive == b.start for a, b in zip(quarters, quarters[1:])))
```

```text
2023-01-29 2023-04-30 91
2023-04-30 2023-07-30 91
2023-07-30 2023-10-29 91
2023-10-29 2024-02-04 98
True
```

## 4. Compute

```python
from pathlib import Path

from fiscalclock import FiscalCalendar

cal = FiscalCalendar(Path("retail-4-5-4.json").read_text(encoding="utf-8"))

here = cal.locate("2024-02-03")
print(cal.format(here.year), "|", cal.format(here.quarter), "|", cal.format(here.week))

fy2023 = cal.period("year", 2023)
print(fy2023.start, fy2023.end_exclusive, fy2023.weeks)
```

```text
FY2023 | FY2023 Q4 | FY2023 W53
2023-01-29 2024-02-04 53
```

The same in JavaScript:

```js
import { readFileSync } from "node:fs";
import { FiscalCalendar } from "fiscalclock";

const cal = new FiscalCalendar(readFileSync("retail-4-5-4.json", "utf8"));

const here = cal.locate("2024-02-03");
console.log(cal.format(here.year), "|", cal.format(here.quarter), "|", cal.format(here.week));

const fy2023 = cal.period("year", 2023);
console.log(fy2023.start, fy2023.end_exclusive, fy2023.weeks);
```

### Periods are half-open

A period holds the days from `start` up to, but not including, `end_exclusive`. Compare with `start <= date < end_exclusive`, and in SQL with `>= start AND < end_exclusive`, not `BETWEEN`. `last_day` is for display. One period's `end_exclusive` is the next one's `start`.

### Civil dates only

Pass a Python `datetime.date`, a JS `Temporal.PlainDate`, a Rust `Date` or an ISO `YYYY-MM-DD` string. A `datetime`, pandas `Timestamp` or JS `Date` is rejected. Convert it to a date in the time zone the organisation reports in; if you do not know that zone, ask.

```python
import datetime as dt
from pathlib import Path

from fiscalclock import FiscalCalendar, FiscalclockError

cal = FiscalCalendar(Path("retail-4-5-4.json").read_text(encoding="utf-8"))

try:
    cal.locate(dt.datetime(2024, 2, 3, 23, 30))
except FiscalclockError as error:
    print(error.code, error.path)

print(cal.format(cal.locate(dt.date(2024, 2, 3)).week))
```

```text
TIMESTAMP_REJECTED date
FY2023 W53
```

## Act on errors by code

Every error has a stable `code`, a JSON `path`, a `message` and often a `hint`. Branch on `code`, never on the message text. The [error catalogue](https://github.com/Karthik-beta/fiscalclock/blob/main/spec/api-v1.md#error-catalogue) says when each code is raised.

| Codes | What to do |
| --- | --- |
| `MISSING_FIELD`, `EXTRA_WEEK_MISSING`, `SHORT_MONTH_POLICY_MISSING`, `CENTURY_PIVOT_MISSING`, `YEAR_NUMBER_COLLISION`, `MAJORITY_TIE` | The definition may lack an organisation's choice, or make one that does not work. Check the source or ask the user. Do not pick a value to make the error go away. |
| `INVALID_JSON`, `UNKNOWN_FIELD`, `INVALID_TYPE`, `INVALID_VALUE`, `UNSUPPORTED_SPEC_VERSION`, `UNSUPPORTED_COMBINATION`, `WEEKS_SUM_MISMATCH`, `QUARTERS_SUM_MISMATCH`, `EXTRA_WEEK_OUT_OF_RANGE`, `SUBDIVISION_YEAR_MISMATCH`, `TABLE_NOT_INCREASING`, `STUB_WITHOUT_FIXED_YEAR`, `STUB_OUT_OF_BOUNDS`, `RULE_CONFLICT`, `DEFAULT_SCHEME_MISSING`, `INVALID_TEMPLATE`, `EXCEPTIONS_OVERLAP`, `CHANGE_NOT_ON_BOUNDARY` | Read `path` and `hint`, compare the definition with the source and fix the transcription. If the source itself gives these values, show the user the conflict. |
| `UNSUPPORTED_FEATURE` | Tell the user that fiscalclock does not support this. Do not approximate it with another rule. |
| `INVALID_DATE`, `TIMESTAMP_REJECTED`, `INVALID_ARGUMENT`, `LEVEL_NOT_NESTED`, `SCHEME_NOT_FOUND`, `TEMPLATE_MISSING` | Fix the calling code. Adding a scheme or template changes the definition, so confirm it with the user. |
| `OUT_OF_RANGE`, `PERIOD_NOT_FOUND`, `ERA_NOT_DEFINED` | Report that the calendar has no answer for this input. Do not substitute a nearby period. |
| `LABEL_NOT_RECOGNISED` | The label matches no template, or names no existing period. Show the user the label and the formats the definition accepts. |
| `AMBIGUOUS_LABEL` | Show every candidate in `details` and let the user choose. |
| `INTERNAL` | Only the C library returns this: a bug in fiscalclock, not in the input. Stop, and show the user the error so that they can report it. |

With two naming schemes, one label can name two years:

```python
from pathlib import Path

from fiscalclock import FiscalCalendar, FiscalclockError

cal = FiscalCalendar(Path("two-schemes.json").read_text(encoding="utf-8"))

try:
    cal.parse("FY2024")
except FiscalclockError as error:
    print(error.code)
    for candidate in error.details["candidates"]:
        period = candidate["period"]
        print(candidate["scheme"], period["year"], period["start"], period["last_day"])
```

```text
AMBIGUOUS_LABEL
by_end 2023 2023-01-29 2024-02-03
by_start 2024 2024-02-04 2025-02-01
```

## Mistakes to avoid

- Deriving a calendar from memory, or from a similar company.
- Writing your own date arithmetic for quarters or weeks next to the library.
- Treating `last_day` as an exclusive bound, or adding a day to it by hand when `end_exclusive` is there.
- Using today's date implicitly: the library reads no clock, so pass the date, and decide which time zone "today" is in.
- Assuming the year number in a label is the calendar year the fiscal year starts in.
- Assuming every year has 52 weeks.
- Adding holidays, business days, pay periods or sprints to a definition. They are out of scope; build them on the date intervals fiscalclock returns.

## Where to look next

- Operations and results: [API spec](https://github.com/Karthik-beta/fiscalclock/blob/main/spec/api-v1.md)
- Guides and every operation in three languages: <https://fiscalclock.karthik.nz>
- Package READMEs: [Python](https://github.com/Karthik-beta/fiscalclock/blob/main/bindings/python/README.md), [npm](https://github.com/Karthik-beta/fiscalclock/blob/main/bindings/js/README.md); Rust API: <https://docs.rs/fiscalclock>
