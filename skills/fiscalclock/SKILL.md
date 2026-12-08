---
name: fiscalclock
description: Compute fiscal years, quarters, periods and weeks (fixed-date, 4-4-5, 4-5-4, 52/53-week and transition years) with the fiscalclock library in Python, JavaScript or Rust. Use when code must find the fiscal period of a date, the bounds of a fiscal quarter, a 53-week year, or format and parse labels such as "Q4 FY2023".
---

# fiscalclock

fiscalclock computes fiscal calendars from a JSON definition. One Rust core backs the Rust crate, the Python package and the npm package, and all three return the same JSON for the same input. Documentation: <https://fiscalclock.karthik.nz>.

## Install

- Python 3.10 or later: `pip install fiscalclock`
- Node.js 22 or later, or a browser: `npm install fiscalclock`
- Rust 1.85 or later: `cargo add fiscalclock`

## Rules

1. There are no built-in or named calendars. Write the organisation's calendar as a JSON definition ([spec version 1](https://github.com/Karthik-beta/fiscalclock/blob/main/spec/definition-v1.md)) and pass it in. Never guess a company's calendar: take the rule from its filings or ask the user.
2. Pass civil dates only: Python `datetime.date`, JS `Temporal.PlainDate`, Rust `Date`, or an ISO `YYYY-MM-DD` string. A datetime, timestamp or JS `Date` is rejected with `TIMESTAMP_REJECTED`.
3. Periods are half-open. Use `start` and `end_exclusive` for arithmetic; `last_day` is for display.
4. Organisation-specific choices have no defaults. Set `naming.schemes.*.year_number` (does "FY2024" mean the year that starts or ends in 2024?) and, for week-based years, `subdivision.extra_week`. Omitting them is a validation error, not a fallback.
5. An ambiguous label returns `AMBIGUOUS_LABEL` with every candidate in `details.candidates`. Show the candidates to the user; do not pick one.
6. Errors carry a stable `code`, a JSON `path`, a `message` and often a `hint`. Branch on `code`, never on the message text.
7. Holidays, business days, pay periods and sprints are out of scope. Build them on the plain date intervals fiscalclock returns.

## A fixed-date year: April to March

```python
import datetime as dt
from fiscalclock import FiscalCalendar

cal = FiscalCalendar({
    "spec_version": 1,
    "year": {"type": "fixed_date", "start": {"month": 4, "day": 1}},
    "week": {"starts_on": "monday", "numbering": "contains_start"},
    "subdivision": {"type": "calendar_months", "month_start_day": 1, "quarters": [3, 3, 3, 3]},
    "naming": {"default": "fy", "schemes": {"fy": {"year_number": "start",
               "templates": {"year": "FY {yyyy}-{yy_next}", "quarter": "Q{q} FY {yyyy}-{yy_next}"}}}},
})

fy = cal.period("year", 2023)
assert fy.start == dt.date(2023, 4, 1)
assert fy.last_day == dt.date(2024, 3, 31)
```

## A 52/53-week retail year (4-5-4)

```python
import datetime as dt
from fiscalclock import FiscalCalendar

definition = {
    "spec_version": 1,
    "year": {"type": "week_based",
             "anchor": {"edge": "end", "month": 1, "day": "last", "rule": "nearest"}},
    "week": {"starts_on": "sunday", "numbering": "contains_start"},
    "subdivision": {"type": "week_pattern", "periods": [4, 5, 4, 4, 5, 4, 4, 5, 4, 4, 5, 4],
                    "quarters": [3, 3, 3, 3], "extra_week": {"period": 12}},
    "naming": {"default": "fy", "schemes": {"fy": {"year_number": "start",
               "templates": {"year": "FY{yyyy}", "quarter": "Q{q} FY{yyyy}"}}}},
}
cal = FiscalCalendar(definition)

fy2023 = cal.period("year", 2023)
assert fy2023.start == dt.date(2023, 1, 29)
assert fy2023.last_day == dt.date(2024, 2, 3)
assert fy2023.weeks == 53

here = cal.locate(dt.date(2024, 2, 3))
assert cal.format(here.quarter) == "Q4 FY2023"
assert cal.parse("Q4 FY2023") == here.quarter
```

The same in JavaScript, where dates are ISO strings:

```js
import { FiscalCalendar } from "fiscalclock";

const cal = new FiscalCalendar(definition); // the definition above, as a JS object
cal.period("year", 2023).last_day;          // "2024-02-03"
cal.format(cal.locate("2024-02-03").quarter); // "Q4 FY2023"
```

## Handling an ambiguous label

```python
from fiscalclock import FiscalclockError

try:
    cal.parse(label)
except FiscalclockError as error:
    if error.code != "AMBIGUOUS_LABEL":
        raise
    for candidate in error.details["candidates"]:
        print(candidate["scheme"], candidate["period"]["start"])
```

## Where to look next

- Definition format: [`spec/definition-v1.md`](https://github.com/Karthik-beta/fiscalclock/blob/main/spec/definition-v1.md)
- Operations and error codes: [`spec/api-v1.md`](https://github.com/Karthik-beta/fiscalclock/blob/main/spec/api-v1.md)
- Python guide: [`bindings/python/README.md`](https://github.com/Karthik-beta/fiscalclock/blob/main/bindings/python/README.md); npm guide: [`bindings/js/README.md`](https://github.com/Karthik-beta/fiscalclock/blob/main/bindings/js/README.md); Rust API: <https://docs.rs/fiscalclock>
