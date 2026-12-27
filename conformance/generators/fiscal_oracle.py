# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Independent implementation of spec/definition-v1.md and spec/api-v1.md.

Standard library only. Written from the spec text, and for `exceptions.history`
from the accepted 0.2.0 design (ADR-0032), without reference to the fiscalclock
sources, so that its answers can serve as expected results.
Dates are handled as proleptic Gregorian ordinals (date.toordinal()), which
lets boundary arithmetic run past 0001-01-01 and 9999-12-31 without overflow.

A calendar is a list of regimes: the top-level `year` and `subdivision`, then one
per history entry. `Calendar.seq` lists every fiscal year in the supported range
in date order: each regime's years, with each entry's transition year between
the previous regime's last year and the entry's first. Every operation works on
positions in that list.

Table years and the `table` subdivision (fiscalclock 0.3.0, ADR-0022) follow the 0.3.0 text of the spec:
a rule with a `table` subdivision produces only the fiscal years between its first and last entry.

Stub years (a `week_pattern` subdivision with `stub` inside a `fixed_date` year, fiscalclock 0.3.0,
ADR-0024) follow the 0.3.0 text of the spec: period 1 ends on the anchor date, the middle periods
are whole weeks, and the last period ends with the fiscal year.

Anchored subdivisions (an `anchored` subdivision inside a `week_based` year, fiscalclock 0.3.0, ADR-0033)
follow the 0.3.0 text of the spec: period k ends on the week end its anchor rule picks from the k-th
target date, and RULE_CONFLICT lists every fiscal year whose last period does not end with the year.

Special periods (`subdivision.special_periods`, fiscalclock 0.3.0, ADR-0034) follow the 0.3.0 text of the spec: empty
periods n + 1 to n + s at the fiscal year's end_exclusive, in the last quarter, never located, never shifted.

Eras (`naming.schemes.*.eras`, fiscalclock 0.3.0, ADR-0037) follow the 0.3.0 text of the spec: `{era}` and `{era_year}` name
the era whose first_year is the last on or before the year number, and parse matches an era label only if that era labels it.
"""

from __future__ import annotations

import bisect
import calendar as _cal
import copy
import hashlib
import re
from dataclasses import dataclass
from datetime import date

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
LEVELS = ["year", "quarter", "period", "week"]
CYCLE_DAYS = 146097
CYCLE_YEARS = 400
MIN_ORD = date(1, 1, 2).toordinal()
MAX_ORD = date(9999, 12, 30).toordinal()


class FiscalError(Exception):
    def __init__(self, code: str, path: str, details=None):
        super().__init__(f"{code} at {path!r}")
        self.code = code
        self.path = path
        self.details = details

    def expect_error(self) -> dict:
        out = {"code": self.code, "path": self.path}
        if self.details is not None:
            out["details"] = self.details
        return out


def weekday_of(o: int) -> int:
    return (o - 1) % 7


def _shift_into_range(y: int) -> tuple[int, int]:
    k = 0
    while y < 1:
        y += CYCLE_YEARS
        k -= 1
    while y > 9999:
        y -= CYCLE_YEARS
        k += 1
    return y, k


def days_in_month(y: int, m: int) -> int:
    y, _ = _shift_into_range(y)
    return _cal.monthrange(y, m)[1]


def ymd_ord(y: int, m: int, d: int) -> int:
    y2, k = _shift_into_range(y)
    return date(y2, m, d).toordinal() + k * CYCLE_DAYS


def civil_year(o: int) -> int:
    k = 0
    while o < 1:
        o += CYCLE_DAYS
        k -= 1
    while o > date.max.toordinal():
        o -= CYCLE_DAYS
        k += 1
    return date.fromordinal(o).year + k * CYCLE_YEARS


def iso(o: int) -> str:
    return date.fromordinal(o).isoformat()


def parse_iso(s, path: str = "date") -> int:
    if not isinstance(s, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", s, re.ASCII):
        raise FiscalError("INVALID_DATE", path)
    try:
        return date(int(s[:4]), int(s[5:7]), int(s[8:])).toordinal()
    except ValueError:
        raise FiscalError("INVALID_DATE", path) from None


@dataclass(frozen=True)
class Span:
    level: str
    index: int | None
    start: int
    end: int
    weeks: int | None
    extra: bool


class Rule:
    """One year rule with its subdivision: the top-level `year` and `subdivision`, or those of one history entry."""

    def __init__(self, year: dict, sub: dict, week_start: int):
        self.kind = year["type"]
        self.sub_kind = sub["type"]
        self.quarters = list(sub["quarters"])
        self.special = sub.get("special_periods") or 0
        # The listed period starts of a table subdivision; the rule's years lie between its first and last entry.
        self.table = [parse_iso(b) for b in sub["boundaries"]] if self.sub_kind == "table" else None
        if self.kind == "table":
            self.year_table = [parse_iso(b) for b in year["boundaries"]]
            self._year_starts = set(self.year_table[:-1])
            assert self.sub_kind == "table"
        elif self.kind == "week_based":
            a = year["anchor"]
            self.edge = a["edge"]
            self.month = a["month"]
            self.day = a["day"]
            self.rule = a["rule"]
            self.qual = week_start if self.edge == "start" else (week_start - 1) % 7
            if self.sub_kind == "week_pattern":
                self.period_weeks = list(sub["periods"])
                self.extra_period = sub["extra_week"]["period"]
                assert sum(self.period_weeks) == 52 and sum(self.quarters) == len(self.period_weeks)
            elif self.sub_kind == "anchored":
                self.months = list(sub["months"])
                self.anchor = sub["anchor"]
                # Every period ends on the day before the week start, as for edge "end" (ADR-0033).
                self.qual_end = (week_start - 1) % 7
                assert len(self.months) in (4, 12) and sum(self.quarters) == len(self.months)
            else:
                assert self.sub_kind == "table"
        else:
            self.month = year["start"]["month"]
            self.day = year["start"]["day"]
            self.short_month = year.get("short_month")
            self.stub = None
            if self.sub_kind == "calendar_months":
                assert sub["month_start_day"] == self.day and sum(self.quarters) == 12
            elif self.sub_kind == "week_pattern":
                self.stub = sub["stub"]["anchor"]
                assert sub["stub"]["absorb"] == "first_and_last" and "extra_week" not in sub
                self.period_weeks = list(sub["periods"])
                assert sum(self.period_weeks) == 52 and sum(self.quarters) == len(self.period_weeks)
                # Period 1 ends on the day before the week start, as for edge "end".
                self.stub_qual = (week_start - 1) % 7
            else:
                assert self.sub_kind == "table"
        self._bounds: dict[int, tuple[int, int]] = {}

    def _boundary(self, y: int) -> int:
        d = days_in_month(y, self.month) if self.day == "last" else self.day
        t = ymd_ord(y, self.month, d)
        before = t - (weekday_of(t) - self.qual) % 7
        if self.rule == "last":
            return before
        after = t + (self.qual - weekday_of(t)) % 7
        if self.rule == "first":
            return after
        return before if t - before <= 3 else after

    def stub_end(self, s: int) -> int:
        """The last day of period 1 of the stub year starting on ordinal s.

        The target is the first (stub month, stub day) on or after s; the qualifying weekday is
        picked from it by the stub rule, counting days directly rather than with weekday offsets.
        """
        a = self.stub
        first = date.fromordinal(s)
        y = first.year
        while True:
            d = days_in_month(y, a["month"]) if a["day"] == "last" else a["day"]
            t = ymd_ord(y, a["month"], d)
            if t >= s:
                break
            y += 1
        candidates = [t + n for n in range(-6, 7) if weekday_of(t + n) == self.stub_qual]
        before = max(c for c in candidates if c <= t)
        after = min(c for c in candidates if c >= t)
        if a["rule"] == "last":
            return before
        if a["rule"] == "first":
            return after
        return before if t - before < after - t or before == after else after

    def stub_starts(self, k: int) -> list[int]:
        """Each period's first day in the stub year with key k, then the year's end_exclusive."""
        s, e = self.bounds(k)
        out, cur = [s], self.stub_end(s) + 1
        for w in self.period_weeks[1:-1]:
            out.append(cur)
            cur += 7 * w
        return out + [cur, e]

    def anchored_starts(self, s: int) -> list[int | None]:
        """Each period's first day in the anchored year starting on ordinal s, then the day after the last period.

        An entry is None, and the list stops, when a target or period end falls after 9999-12-31.

        Walks forward one day at a time to each target date (the next day in the target month with the anchor's
        day number), then picks the week end from the days around it.
        """
        a, out, o = self.anchor, [s], s
        for i, m in enumerate(self.months):
            if i > 0:
                o += 1  # strictly after the previous target
            while True:
                if o > date.max.toordinal():
                    return out + [None]
                d = date.fromordinal(o)
                want = days_in_month(d.year, m) if a["day"] == "last" else a["day"]
                if d.month == m and d.day == want:
                    break
                o += 1
            near = [o + n for n in range(-6, 7) if weekday_of(o + n) == self.qual_end]
            before = max(c for c in near if c <= o)
            after = min(c for c in near if c >= o)
            if a["rule"] == "last":
                end = before
            elif a["rule"] == "first":
                end = after
            else:
                end = before if o - before < after - o or before == after else after
            if end + 1 > date.max.toordinal():
                return out + [None]
            out.append(end + 1)
        return out

    def anchored_errors(self, base: str) -> list[FiscalError]:
        """RULE_CONFLICT of ADR-0033 over every fiscal year in the supported range, with every conflicting year in details."""
        years = []
        for k in range(-1, 10002):
            s, e = self.bounds(k)
            if s < MIN_ORD or e - 1 > MAX_ORD:
                continue
            st = self.anchored_starts(s)
            if st[-1] is None:
                years.append({"start": iso(s), "end_exclusive": iso(e), "subdivision_end_exclusive": None})
            elif st[-1] != e or any(b <= a for a, b in zip(st, st[1:])):
                years.append({"start": iso(s), "end_exclusive": iso(e), "subdivision_end_exclusive": iso(st[-1])})
        if years:
            return [FiscalError("RULE_CONFLICT", base + "subdivision.anchor", {"years": years})]
        return []

    def stub_errors(self, base: str) -> list[FiscalError]:
        """The seven-day bound of ADR-0024 over every fiscal year in the supported range."""
        first_nominal, last_nominal = 7 * self.period_weeks[0], 7 * self.period_weeks[-1]
        for k in range(0, 10001):
            s, e = self.bounds(k)
            if s < MIN_ORD or e - 1 > MAX_ORD:
                continue
            st = self.stub_starts(k)
            first, last = st[1] - st[0], st[-1] - st[-2]
            if first <= 0 or abs(first - first_nominal) >= 7 or last <= 0 or abs(last - last_nominal) >= 7:
                return [FiscalError("STUB_OUT_OF_BOUNDS", base + "subdivision.stub")]
        return []

    def adjusted(self, y: int, m: int, d: int) -> int:
        dim = days_in_month(y, m)
        if d <= dim:
            return ymd_ord(y, m, d)
        if self.short_month == "clamp":
            return ymd_ord(y, m, dim)
        assert self.short_month == "next"
        return ymd_ord(y, m, dim) + 1

    def bounds(self, k: int) -> tuple[int, int]:
        """First day and end_exclusive of the year with key k: its start year (fixed_date), anchor year (week_based) or table index (table)."""
        if k not in self._bounds:
            if self.kind == "table":
                b = self.year_table[k], self.year_table[k + 1]
            elif self.kind == "fixed_date":
                b = self.adjusted(k, self.month, self.day), self.adjusted(k + 1, self.month, self.day)
            elif self.edge == "end":
                b = self._boundary(k - 1) + 1, self._boundary(k) + 1
            else:
                b = self._boundary(k), self._boundary(k + 1)
            self._bounds[k] = b
        return self._bounds[k]

    def key_of(self, o: int) -> int:
        if self.kind == "table":
            k = bisect.bisect_right(self.year_table, o) - 1
            assert 0 <= k < len(self.year_table) - 1, "no listed year contains ordinal %d" % o
            return k
        y = civil_year(o)
        for k in (y - 1, y, y + 1, y - 2, y + 2):
            s, e = self.bounds(k)
            if s <= o < e:
                return k
        raise AssertionError("no fiscal year contains ordinal %d" % o)

    def year_starts(self, o: int) -> bool:
        """Whether o is the first day of a fiscal year under the `year` block alone."""
        if self.kind == "table":
            return o in self._year_starts
        return self.bounds(self.key_of(o))[0] == o

    def starts_year(self, o: int, allow_end: bool = False) -> bool:
        """Whether o is the first day of a fiscal year this rule produces; with allow_end, also the day after its table's last year."""
        if self.table is None:
            return self.year_starts(o)
        lo, hi = self.table[0], self.table[-1]
        return (lo <= o < hi and self.year_starts(o)) or (allow_end and o == hi)

    def year_starts_between(self, a: int, b: int) -> list[int]:
        """The first days of the `year` block's fiscal years in [a, b), where a is one of them."""
        if self.kind == "table":
            return [x for x in self.year_table[:-1] if a <= x < b]
        out, k = [], self.key_of(a)
        while self.bounds(k)[0] < b:
            out.append(self.bounds(k)[0])
            k += 1
        return out

    def table_errors(self, base: str) -> list[FiscalError]:
        """The cross-block checks of a table subdivision against its year block (definition-v1.md, Cross-block checks)."""
        t, path = self.table, base + "subdivision."
        errors = []
        if not self.year_starts(t[0]):
            errors.append(FiscalError("SUBDIVISION_YEAR_MISMATCH", path + "boundaries[0]"))
        if not (self.year_starts(t[-1]) or (self.kind == "table" and t[-1] == self.year_table[-1])):
            errors.append(FiscalError("SUBDIVISION_YEAR_MISMATCH", path + "boundaries[%d]" % (len(t) - 1)))
        if errors:
            return errors
        starts = self.year_starts_between(t[0], t[-1])
        listed = set(t)
        if any(s not in listed for s in starts):
            return [FiscalError("SUBDIVISION_YEAR_MISMATCH", path + "boundaries")]
        for s, e in zip(starts, starts[1:] + [t[-1]]):
            if bisect.bisect_left(t, e) - bisect.bisect_left(t, s) != sum(self.quarters):
                return [FiscalError("QUARTERS_SUM_MISMATCH", path + "quarters")]
        return []


@dataclass(frozen=True)
class Change:
    """One exceptions.history entry: the new regime starts on `frm`, after an optional transition year from `start`."""

    frm: int
    start: int | None
    sub: dict | None


@dataclass(frozen=True)
class FiscalYear:
    """One fiscal year of the timeline: a year of regime `regime` (its rule's key `key`), or a transition (regime None)."""

    start: int
    end: int
    regime: int | None
    key: int | None
    transition: dict | None


class Calendar:
    def __init__(self, definition: dict):
        self.definition = definition
        self.week_start = WEEKDAYS.index(definition["week"]["starts_on"])
        # Regime 0 is the top-level year and subdivision; history entry i is regime i + 1.
        self.rules = [Rule(definition["year"], definition["subdivision"], self.week_start)]
        self.history: list[Change] = []
        exceptions = definition.get("exceptions")
        if exceptions is not None:
            for entry in exceptions["history"]:
                self.rules.append(Rule(entry["year"], entry["subdivision"], self.week_start))
                t = entry.get("transition")
                self.history.append(Change(parse_iso(entry["from"]), None if t is None else parse_iso(t["start"]), None if t is None else t["subdivision"]))
        naming = definition["naming"]
        self.default_scheme = naming["default"]
        self.schemes = naming["schemes"]
        self._seq: list[FiscalYear] | None = None
        self._starts: list[int] | None = None
        self._totals: list[tuple[int, int, int]] | None = None
        self._numbers: dict[str, dict[int, list[int]]] = {}
        self._spans: dict[tuple[int, str], list[Span]] = {}

    # Validation that needs dates ------------------------------------------

    def change_errors(self) -> list[FiscalError]:
        """The cross-block checks (table subdivisions and exceptions.history), which the spec runs once every block is otherwise valid."""
        errors = []
        for r, rule in enumerate(self.rules):
            if rule.table is not None:
                errors += rule.table_errors("" if r == 0 else f"exceptions.history[{r - 1}].")
            if getattr(rule, "stub", None) is not None:
                errors += rule.stub_errors("" if r == 0 else f"exceptions.history[{r - 1}].")
            if rule.sub_kind == "anchored":
                errors += rule.anchored_errors("" if r == 0 else f"exceptions.history[{r - 1}].")
        for i, ch in enumerate(self.history):
            base = f"exceptions.history[{i}]"
            prev, own = self.rules[i], self.rules[i + 1]
            c, c_path = (ch.frm, base + ".from") if ch.start is None else (ch.start, base + ".transition.start")
            if i >= 1 and c <= self.history[i - 1].frm:
                errors.append(FiscalError("EXCEPTIONS_OVERLAP", c_path))
            if not prev.starts_year(c, allow_end=True):
                errors.append(FiscalError("CHANGE_NOT_ON_BOUNDARY", c_path))
            if not own.starts_year(ch.frm):
                errors.append(FiscalError("CHANGE_NOT_ON_BOUNDARY", base + ".from"))
            if ch.sub is None:
                continue
            sub_path = base + ".transition.subdivision"
            first, after = date.fromordinal(ch.start), date.fromordinal(ch.frm)
            if ch.sub["type"] == "calendar_months":
                if ch.sub["month_start_day"] != first.day or ch.sub["month_start_day"] != after.day:
                    errors.append(FiscalError("SUBDIVISION_YEAR_MISMATCH", sub_path + ".month_start_day"))
                elif sum(ch.sub["quarters"]) != (after.year - first.year) * 12 + after.month - first.month:
                    errors.append(FiscalError("QUARTERS_SUM_MISMATCH", sub_path + ".quarters"))
            else:
                assert ch.sub["type"] == "week_pattern"
                whole_weeks = (ch.frm - ch.start) % 7 == 0
                if weekday_of(ch.start) != self.week_start or not whole_weeks:
                    errors.append(FiscalError("SUBDIVISION_YEAR_MISMATCH", sub_path + ".type"))
                if whole_weeks and sum(ch.sub["periods"]) != (ch.frm - ch.start) // 7:
                    errors.append(FiscalError("WEEKS_SUM_MISMATCH", sub_path + ".periods"))
        # A stable sort: two CHANGE_NOT_ON_BOUNDARY errors at one `from` keep the previous regime's first.
        return sorted(errors, key=lambda err: (err.path, err.code))

    def validation_errors(self) -> list[FiscalError]:
        """Cross-block errors if there are any, otherwise the year-number checks (which run only after them)."""
        return self.change_errors() or self.naming_errors()

    # The sequence of fiscal years ------------------------------------------

    @property
    def seq(self) -> list[FiscalYear]:
        """Every fiscal year that lies wholly in the supported range, in date order."""
        if self._seq is None:
            assert not self.change_errors(), self.change_errors()
            years: list[FiscalYear] = []
            lower = None
            for r, rule in enumerate(self.rules):
                ch = self.history[r] if r < len(self.history) else None
                upper = None if ch is None else (ch.frm if ch.start is None else ch.start)
                a = MIN_ORD if lower is None else max(lower, MIN_ORD)
                b = MAX_ORD if upper is None else min(upper - 1, MAX_ORD)
                if rule.table is not None:
                    a, b = max(a, rule.table[0]), min(b, rule.table[-1] - 1)
                if a <= b:
                    for k in range(rule.key_of(a), rule.key_of(b) + 1):
                        s, e = rule.bounds(k)
                        inside = rule.table is None or (rule.table[0] <= s and e <= rule.table[-1])
                        if inside and (lower is None or s >= lower) and (upper is None or e <= upper):
                            years.append(FiscalYear(s, e, r, k, None))
                if ch is not None:
                    if ch.start is not None:
                        years.append(FiscalYear(ch.start, ch.frm, None, None, ch.sub))
                    lower = ch.frm
            self._seq = [y for y in years if y.start >= MIN_ORD and y.end - 1 <= MAX_ORD]
            assert all(a.end == b.start for a, b in zip(self._seq, self._seq[1:])), "fiscal years must tile"
        return self._seq

    def key_bounds(self, k: int) -> tuple[int, int]:
        fy = self.seq[k]
        return fy.start, fy.end

    def in_range(self, k: int) -> bool:
        return 0 <= k < len(self.seq)

    def last_key(self) -> int:
        return len(self.seq) - 1

    def find(self, o: int) -> int | None:
        """The key of the supported fiscal year that contains ordinal o, or None."""
        if self._starts is None:
            self._starts = [fy.start for fy in self.seq]
        k = bisect.bisect_right(self._starts, o) - 1
        if k < 0 or o >= self.seq[k].end:
            return None
        return k

    def week_pattern(self, k: int) -> bool:
        """Whether fiscal year k's subdivision is week_pattern (a week_based regime's, or a week_pattern transition's)."""
        fy = self.seq[k]
        if fy.regime is None:
            return fy.transition["type"] == "week_pattern"
        return self.rules[fy.regime].sub_kind in ("week_pattern", "anchored")

    def whole_weeks(self, k: int) -> bool:
        """Whether every period of fiscal year k is whole weeks, so that `weeks` is set: week_pattern without a stub."""
        fy = self.seq[k]
        return self.week_pattern(k) and (fy.regime is None or self.rules[fy.regime].kind == "week_based")

    # Year numbers -------------------------------------------------------

    def scheme_number(self, k: int, scheme: str) -> int | None:
        """The year number of fiscal year k, or None under "majority" when no calendar year holds more than half its days."""
        sc = self.schemes[scheme]
        s, e = self.key_bounds(k)
        rule = sc["year_number"]
        if rule == "start":
            y = civil_year(s)
        elif rule == "end":
            y = civil_year(e - 1)
        else:
            assert rule == "majority"
            winners = []
            for cy in range(civil_year(s), civil_year(e - 1) + 1):
                days = min(e, ymd_ord(cy + 1, 1, 1)) - max(s, ymd_ord(cy, 1, 1))
                if 2 * days > e - s:
                    winners.append(cy)
            if not winners:
                return None
            (y,) = winners
        return y + sc.get("offset", 0)

    def number(self, k: int) -> int:
        return self.scheme_number(k, self.default_scheme)

    def key_for_scheme_number(self, n: int, scheme: str) -> int | None:
        if scheme not in self._numbers:
            table: dict[int, list[int]] = {}
            for k in range(len(self.seq)):
                table.setdefault(self.scheme_number(k, scheme), []).append(k)
            self._numbers[scheme] = table
        keys = self._numbers[scheme].get(n)
        if keys is None:
            return None
        assert len(keys) == 1, "year number %d names two fiscal years" % n
        return keys[0]

    def naming_errors(self) -> list[FiscalError]:
        """MAJORITY_TIE or YEAR_NUMBER_COLLISION per scheme, over every fiscal year in the supported range.

        Within a run of years made by one regime's rule the numbers must be consecutive. Across a change
        (a regime's last year, the transition if any, the next regime's first year) each number must be
        greater than the one before, so a number may be skipped there and nowhere else.

        details.years follows definition-v1.md, Year numbers must be unique: for MAJORITY_TIE the calendar year in which
        each of the first five tied fiscal years starts, without offset; for YEAR_NUMBER_COLLISION the first five distinct
        affected numbers in date order, offset included, where a pair in one run affects the repeated number, or else the
        first skipped number (earlier + 1), and a pair across a change affects the later year's number.
        """
        errors = []
        for name in sorted(self.schemes):
            path = f"naming.schemes.{name}.year_number"
            numbers = [self.scheme_number(k, name) for k in range(len(self.seq))]
            if None in numbers:
                tied = [civil_year(self.seq[k].start) for k, n in enumerate(numbers) if n is None]
                errors.append(FiscalError("MAJORITY_TIE", path, {"years": tied[:5]}))
                continue
            affected = []
            for k in range(len(self.seq) - 1):
                a, b = numbers[k], numbers[k + 1]
                same_run = self.seq[k].regime is not None and self.seq[k].regime == self.seq[k + 1].regime
                if same_run and b != a + 1:
                    year = a if b == a else a + 1
                elif not same_run and b <= a:
                    year = b
                else:
                    continue
                if year not in affected:
                    affected.append(year)
                    if len(affected) == 5:
                        break
            if affected:
                errors.append(FiscalError("YEAR_NUMBER_COLLISION", path, {"years": affected}))
        return sorted(errors, key=lambda err: (err.path, err.code))

    # Structure ---------------------------------------------------------

    def spans(self, k: int, level: str) -> list[Span]:
        if (k, level) not in self._spans:
            self._spans[(k, level)] = self._make_spans(k, level)
        return self._spans[(k, level)]

    def _make_spans(self, k: int, level: str) -> list[Span]:
        fy = self.seq[k]
        s, e = fy.start, fy.end
        pattern = self.whole_weeks(k)
        if level == "year":
            # Only a week_pattern regime has an extra week; an anchored year of 53 weeks has none (ADR-0033).
            long_year = pattern and fy.regime is not None and self.rules[fy.regime].sub_kind == "week_pattern" and (e - s) // 7 == 53
            return [Span("year", None, s, e, (e - s) // 7 if pattern else None, long_year)]
        if level == "week":
            return self._week_spans(k)
        periods = self._period_spans(k)
        if level == "period":
            special = 0 if fy.regime is None else self.rules[fy.regime].special
            n = len(periods)
            return periods + [Span("period", n + j, e, e, 0 if pattern else None, False) for j in range(1, special + 1)]
        quarters = self.rules[fy.regime].quarters if fy.regime is not None else fy.transition["quarters"]
        out, i = [], 0
        for q, n in enumerate(quarters, start=1):
            group = periods[i : i + n]
            i += n
            weeks = sum(p.weeks for p in group) if pattern else None
            out.append(Span("quarter", q, group[0].start, group[-1].end, weeks, any(p.extra for p in group)))
        assert i == len(periods)
        return out

    def _period_spans(self, k: int) -> list[Span]:
        fy = self.seq[k]
        s, e = fy.start, fy.end
        if fy.regime is None:
            t = fy.transition
            if t["type"] == "week_pattern":
                out, cur = [], s
                for i, w in enumerate(t["periods"], start=1):
                    out.append(Span("period", i, cur, cur + 7 * w, w, False))
                    cur += 7 * w
                assert cur == e
                return out
            first, after = date.fromordinal(s), date.fromordinal(e)
            months = (after.year - first.year) * 12 + after.month - first.month
            starts = []
            for i in range(months):
                m0 = first.month - 1 + i
                starts.append(ymd_ord(first.year + m0 // 12, m0 % 12 + 1, t["month_start_day"]))
            starts.append(e)
            assert starts[0] == s
            return [Span("period", i + 1, starts[i], starts[i + 1], None, False) for i in range(months)]
        rule = self.rules[fy.regime]
        if rule.table is not None:
            # Period k is the k-th listed period starting on or after the year's first day.
            t = rule.table
            i0, i1 = bisect.bisect_left(t, s), bisect.bisect_left(t, e)
            assert t[i0] == s and t[i1] == e
            return [Span("period", j + 1, t[i0 + j], t[i0 + j + 1], None, False) for j in range(i1 - i0)]
        if rule.sub_kind == "anchored":
            st = rule.anchored_starts(s)
            assert st[-1] == e
            return [Span("period", i + 1, st[i], st[i + 1], (st[i + 1] - st[i]) // 7, False) for i in range(len(st) - 1)]
        if getattr(rule, "stub", None) is not None:
            st = rule.stub_starts(fy.key)
            assert st[0] == s and st[-1] == e and all(a < b for a, b in zip(st, st[1:]))
            return [Span("period", i + 1, st[i], st[i + 1], None, False) for i in range(len(st) - 1)]
        if rule.kind == "week_based":
            long_year = (e - s) // 7 == 53
            out, cur = [], s
            for i, w in enumerate(rule.period_weeks, start=1):
                extra = long_year and i == rule.extra_period
                w += 1 if extra else 0
                out.append(Span("period", i, cur, cur + 7 * w, w, extra))
                cur += 7 * w
            assert cur == e
            return out
        starts = []
        for i in range(12):
            m0 = rule.month - 1 + i
            starts.append(rule.adjusted(fy.key + m0 // 12, m0 % 12 + 1, rule.day))
        starts.append(e)
        assert starts[0] == s
        return [Span("period", i + 1, starts[i], starts[i + 1], None, False) for i in range(12)]

    def _week_spans(self, k: int) -> list[Span]:
        """Week 1 runs from the year's first day to the day before the next week start; the last week ends with the year."""
        fy = self.seq[k]
        s, e = fy.start, fy.end
        pattern = self.whole_weeks(k)
        rule = self.rules[fy.regime] if fy.regime is not None else None
        extra_idx = None
        if rule is not None and rule.kind == "week_based" and rule.sub_kind == "week_pattern" and (e - s) // 7 == 53:
            extra_idx = sum(rule.period_weeks[: rule.extra_period]) + 1
        out, cur, i = [], s, 1
        while cur < e:
            step = (self.week_start - weekday_of(cur)) % 7 or 7
            nxt = min(cur + step, e)
            out.append(Span("week", i, cur, nxt, (nxt - cur) // 7 if pattern else None, i == extra_idx))
            cur, i = nxt, i + 1
        if pattern:
            assert all(w.end - w.start == 7 for w in out)
        if rule is not None and rule.kind == "fixed_date" and rule.sub_kind != "table":
            assert 53 <= len(out) <= 54
        return out

    def period_value(self, k: int, sp: Span) -> dict:
        return {
            "level": sp.level,
            "year": self.number(k),
            "index": sp.index,
            "start": iso(sp.start),
            "end_exclusive": iso(sp.end),
            "last_day": iso(sp.end - 1),
            "days": sp.end - sp.start,
            "weeks": sp.weeks,
            "has_extra_week": sp.extra,
        }

    # Operations --------------------------------------------------------

    def _resolve(self, level: str, year: int, index, path_year="year", path_index="index") -> tuple[int, Span]:
        if level not in LEVELS:
            raise FiscalError("INVALID_ARGUMENT", "level")
        k = self.key_for_scheme_number(year, self.default_scheme)
        if k is None:
            skipped = self.number(0) <= year <= self.number(self.last_key())
            raise FiscalError("PERIOD_NOT_FOUND" if skipped else "OUT_OF_RANGE", path_year)
        spans = self.spans(k, level)
        if level == "year":
            return k, spans[0]
        if not isinstance(index, int) or not 1 <= index <= len(spans):
            raise FiscalError("PERIOD_NOT_FOUND", path_index)
        return k, spans[index - 1]

    def period(self, level: str, year: int, index=None) -> dict:
        k, sp = self._resolve(level, year, index)
        return self.period_value(k, sp)

    def _arg_period(self, p: dict) -> tuple[int, Span]:
        try:
            return self._resolve(p["level"], p["year"], p.get("index"), "period", "period")
        except FiscalError as err:
            raise FiscalError(err.code, "period") from None

    def locate(self, d: str) -> dict:
        o = parse_iso(d)
        k = self.find(o)
        if k is None:
            raise FiscalError("OUT_OF_RANGE", "date")
        found = {}
        for level in LEVELS:
            (sp,) = [x for x in self.spans(k, level) if x.start <= o < x.end]
            found[level] = sp
        out = {"date": d}
        for level in LEVELS:
            out[level] = self.period_value(k, found[level])
        out["day_of_year"] = o - found["year"].start + 1
        out["day_of_quarter"] = o - found["quarter"].start + 1
        out["day_of_period"] = o - found["period"].start + 1
        out["day_of_week"] = (weekday_of(o) - self.week_start) % 7 + 1
        return out

    def special(self, k: int) -> int:
        """The number of special periods of fiscal year k (none in a transition)."""
        fy = self.seq[k]
        return 0 if fy.regime is None else self.rules[fy.regime].special

    def count(self, k: int, level: str) -> int:
        """The number of regular quarters, periods or weeks: special periods are not counted."""
        return len(self.spans(k, level)) - (self.special(k) if level == "period" else 0)

    def is_special(self, k: int, sp: Span) -> bool:
        return sp.level == "period" and sp.index > self.count(k, "period")

    def shift(self, p: dict, n: int) -> dict:
        """Steps through the sequence of fiscal years, and through each year's own quarters, periods or weeks."""
        k, sp = self._arg_period(p)
        if not isinstance(n, int) or isinstance(n, bool):
            raise FiscalError("INVALID_ARGUMENT", "n")
        if sp.level == "year":
            if not self.in_range(k + n):
                raise FiscalError("OUT_OF_RANGE", "n")
            return self.period_value(k + n, self.spans(k + n, "year")[0])
        if self.is_special(k, sp):
            raise FiscalError("INVALID_ARGUMENT", "period")
        idx = sp.index + n
        while idx > self.count(k, sp.level):
            idx -= self.count(k, sp.level)
            k += 1
            if not self.in_range(k):
                raise FiscalError("OUT_OF_RANGE", "n")
        while idx < 1:
            k -= 1
            if not self.in_range(k):
                raise FiscalError("OUT_OF_RANGE", "n")
            idx += self.count(k, sp.level)
        return self.period_value(k, self.spans(k, sp.level)[idx - 1])

    def parent(self, p: dict) -> dict:
        k, sp = self._arg_period(p)
        up = {
            "quarter": "year",
            "period": "quarter",
            "week": "period" if self.week_pattern(k) else "year",
        }.get(sp.level)
        if up is None:
            raise FiscalError("INVALID_ARGUMENT", "period")
        if self.is_special(k, sp):
            return self.period_value(k, self.spans(k, "quarter")[-1])
        (par,) = [x for x in self.spans(k, up) if x.start <= sp.start < x.end]
        return self.period_value(k, par)

    def children(self, p: dict, level: str) -> list[dict]:
        k, sp = self._arg_period(p)
        if level not in LEVELS:
            raise FiscalError("INVALID_ARGUMENT", "level")
        if not self.week_pattern(k) and level == "week" and sp.level in ("quarter", "period"):
            raise FiscalError("LEVEL_NOT_NESTED", "level")
        assert LEVELS.index(level) > LEVELS.index(sp.level)
        # A special period lies at the year's end, inside the year and its last quarter.
        out = [x for x in self.spans(k, level) if sp.start <= x.start < sp.end or (x.start == x.end == sp.end == self.seq[k].end and sp.start < sp.end)]
        return [self.period_value(k, x) for x in out]

    def years(self, first: int, last: int) -> list[dict]:
        """Every fiscal year whose number lies in [first, last]; empty only where numbers are skipped."""
        if last < first or last - first + 1 > 10000:
            raise FiscalError("INVALID_ARGUMENT", "to")
        lowest, highest = self.number(0), self.number(self.last_key())
        if not lowest <= first <= highest:
            raise FiscalError("OUT_OF_RANGE", "from")
        if not lowest <= last <= highest:
            raise FiscalError("OUT_OF_RANGE", "to")
        keys = [self.key_for_scheme_number(n, self.default_scheme) for n in range(first, last + 1)]
        return [self.period_value(k, self.spans(k, "year")[0]) for k in keys if k is not None]

    # Labels --------------------------------------------------------------

    @staticmethod
    def era_of(eras: dict, number: int) -> dict | None:
        """The era that labels year number `number`: the last listed era whose first_year is on or before it."""
        found = None
        for era in eras["list"]:
            if era["first_year"] <= number:
                found = era
        return found

    def _fill(self, template: str, number: int, k: int, sp: Span, eras: dict | None = None) -> str:
        if "{yyyy}" in template and not 1 <= number <= 9999:
            raise FiscalError("OUT_OF_RANGE", "period")
        era_name = era_year = ""
        if "{era}" in template:
            era = self.era_of(eras, number)
            if era is None:
                raise FiscalError("ERA_NOT_DEFINED", "period")
            n = number - era["year_one"] + 1
            era_name, era_year = era["name"], eras["year_one"] if n == 1 else str(n)
        values = {
            "era": era_name,
            "era_year": era_year,
            "yyyy": "%04d" % number,
            "yy": "%02d" % (number % 100),
            "yy_next": "%02d" % ((number + 1) % 100),
            "yy_end": "%02d" % (civil_year(self.seq[k].end - 1) % 100),
            "q": str(sp.index),
            "pp": "%02d" % (sp.index or 0),
            "ww": "%02d" % (sp.index or 0),
        }
        return re.sub(r"\{([a-z_]+)\}", lambda m: values[m.group(1)], template)

    def format(self, p: dict, scheme: str | None = None) -> dict:
        k, sp = self._arg_period(p)
        name = self.default_scheme if scheme is None else scheme
        if name not in self.schemes:
            raise FiscalError("SCHEME_NOT_FOUND", "scheme")
        template = self.schemes[name]["templates"].get(sp.level)
        if template is None:
            raise FiscalError("TEMPLATE_MISSING", "period")
        return {"label": self._fill(template, self.scheme_number(k, name), k, sp, self.schemes[name].get("eras")), "scheme": name}

    @staticmethod
    def _compile(template: str, eras: dict | None = None) -> re.Pattern:
        widths = {"yyyy": "[0-9]{4}", "yy": "[0-9]{2}", "yy_next": "[0-9]{2}", "yy_end": "[0-9]{2}", "q": "[1-9][0-9]?", "pp": "[0-9]{2}", "ww": "[0-9]{2}"}
        if eras is not None:
            widths["era"] = "|".join(re.escape(e["name"]) for e in eras["list"])
            widths["era_year"] = re.escape(eras["year_one"]) + "|[1-9][0-9]{0,8}"
        out, pos = [], 0
        for m in re.finditer(r"\{([a-z_]+)\}", template):
            out.append(re.escape(template[pos : m.start()]))
            out.append("(?P<%s>%s)" % (m.group(1), widths[m.group(1)]))
            pos = m.end()
        out.append(re.escape(template[pos:]))
        return re.compile("".join(out))

    def parse(self, label: str) -> dict:
        """api-v1.md, parse. With no candidate, the label is OUT_OF_RANGE only when some whole-label match names a
        number outside the scheme's first..last supported numbers and no match names one inside (a skipped number is inside)."""
        found = []
        matched_inside = matched_outside = False
        for name in sorted(self.schemes):
            sc = self.schemes[name]
            lowest, highest = self.scheme_number(0, name), self.scheme_number(self.last_key(), name)
            for level in LEVELS:
                template = sc["templates"].get(level)
                if template is None:
                    continue
                m = self._compile(template, sc.get("eras")).fullmatch(label)
                if not m:
                    continue
                g = m.groupdict()
                if "era" in g:
                    eras = sc["eras"]
                    (era,) = [e for e in eras["list"] if e["name"] == g["era"]]
                    n = 1 if g["era_year"] == eras["year_one"] else int(g["era_year"])
                    number = era["year_one"] + n - 1
                    if self.era_of(eras, number) is not era or ("yyyy" in g and int(g["yyyy"]) != number):
                        continue
                elif "yyyy" in g:
                    number = int(g["yyyy"])
                else:
                    pivot = sc["century_pivot"]
                    number = next(y for y in range(pivot - 99, pivot + 1) if y % 100 == int(g["yy"]))
                if not lowest <= number <= highest:
                    matched_outside = True
                    continue
                matched_inside = True
                if "yy" in g and int(g["yy"]) != number % 100:
                    continue
                if "yy_next" in g and int(g["yy_next"]) != (number + 1) % 100:
                    continue
                k = self.key_for_scheme_number(number, name)
                if k is None:
                    continue
                if "yy_end" in g and int(g["yy_end"]) != civil_year(self.seq[k].end - 1) % 100:
                    continue
                spans = self.spans(k, level)
                if level == "year":
                    sp = spans[0]
                else:
                    idx = int(g.get("q") or g.get("pp") or g.get("ww"))
                    if not 1 <= idx <= len(spans):
                        continue
                    sp = spans[idx - 1]
                found.append((sp.start, name, level, self.period_value(k, sp)))
        merged = {}
        for start, name, level, value in found:
            merged.setdefault((level, start, value["index"]), (start, name, level, value))
        cands = sorted(merged.values(), key=lambda c: (c[0], c[1]))
        if not cands:
            raise FiscalError("OUT_OF_RANGE" if matched_outside and not matched_inside else "LABEL_NOT_RECOGNISED", "label")
        if len(cands) > 1:
            details = {"candidates": [{"period": c[3], "scheme": c[1], "level": c[2]} for c in cands]}
            raise FiscalError("AMBIGUOUS_LABEL", "label", details)
        return cands[0][3]

    # Range operations (ADR-0043) -------------------------------------------

    def _regular(self, k: int, level: str) -> list[Span]:
        """The spans of fiscal year k at level that hold days: special periods are dropped."""
        return [x for x in self.spans(k, level) if x.end > x.start]

    def overlapping(self, level: str, start: str, end_exclusive: str) -> list[dict]:
        if level not in LEVELS:
            raise FiscalError("INVALID_ARGUMENT", "level")
        s, e = parse_iso(start, "start"), parse_iso(end_exclusive, "end_exclusive")
        if e < s or e - s > CYCLE_DAYS:
            raise FiscalError("INVALID_ARGUMENT", "end_exclusive")
        if s == e:
            return []
        k0, k1 = self.find(s), self.find(e - 1)
        if k0 is None:
            raise FiscalError("OUT_OF_RANGE", "start")
        if k1 is None:
            raise FiscalError("OUT_OF_RANGE", "end_exclusive")
        return [self.period_value(k, x) for k in range(k0, k1 + 1) for x in self._regular(k, level) if x.start < e and s < x.end]

    def to_date(self, level: str, date_: str) -> dict:
        if level not in LEVELS:
            raise FiscalError("INVALID_ARGUMENT", "level")
        o = parse_iso(date_)
        k = self.find(o)
        if k is None:
            raise FiscalError("OUT_OF_RANGE", "date")
        (sp,) = [x for x in self._regular(k, level) if x.start <= o < x.end]
        return {"period": self.period_value(k, sp), "start": iso(sp.start), "end_exclusive": iso(o + 1), "days": o - sp.start + 1}

    def trailing(self, level: str, date_: str, n) -> list[dict]:
        """Walks back through each fiscal year's spans, newest first, then reverses."""
        if level not in LEVELS:
            raise FiscalError("INVALID_ARGUMENT", "level")
        o = parse_iso(date_)
        if isinstance(n, bool) or not isinstance(n, int):
            raise FiscalError("INVALID_ARGUMENT", "n")
        if not 1 <= n <= 10_000:
            raise FiscalError("INVALID_ARGUMENT", "n")
        k = self.find(o)
        if k is None:
            raise FiscalError("OUT_OF_RANGE", "date")
        out = []
        while len(out) < n:
            if k < 0:
                raise FiscalError("OUT_OF_RANGE", "n")
            for x in reversed(self._regular(k, level)):
                if x.start <= o and len(out) < n:
                    out.append(self.period_value(k, x))
            k -= 1
        return out[::-1]

    # Check (ADR-0056) ------------------------------------------------------

    def check(self, ends, rows) -> dict:
        if ends not in ("inclusive", "exclusive"):
            raise FiscalError("INVALID_ARGUMENT", "ends")
        if not isinstance(rows, list) or len(rows) > 10_000:
            raise FiscalError("INVALID_ARGUMENT", "rows")
        results = []
        for i, row in enumerate(rows):
            results.append(self._check_row(ends, row, f"rows[{i}]"))
            if sum(len(r["candidates"]) for r in results) > 100_000:
                raise FiscalError("INVALID_ARGUMENT", "rows")
        counts = {status: sum(r["status"] == status for r in results) for status in ("match", "mismatch", "unknown", "ambiguous")}
        return {"rows": results, "counts": counts}

    def _check_row(self, ends: str, row, at: str) -> dict:
        def need(key: str, ok: bool) -> None:
            if not ok:
                raise FiscalError("INVALID_ARGUMENT", f"{at}.{key}" if key else at)

        def is_int(v) -> bool:
            return isinstance(v, int) and not isinstance(v, bool)

        need("", isinstance(row, dict))
        row = {k: v for k, v in row.items() if v is not None}
        need("", "label" in row or "level" in row)
        need("label", not ("label" in row and "level" in row))
        level, year, index = row.get("level"), row.get("year"), row.get("index")
        if "label" in row:
            need("label", isinstance(row["label"], str))
        else:
            need("level", level in LEVELS)
            need("year", is_int(year))
            need("index", index is None or is_int(index))
        need("start", isinstance(row.get("start"), str))
        start = parse_iso(row["start"], f"{at}.start")
        need("end", isinstance(row.get("end"), str))
        end = parse_iso(row["end"], f"{at}.end")
        try:
            if "label" in row:
                p = self.parse(row["label"])
            else:
                self.period("year", year)
                need("index", (level == "year") == (index is None))
                p = self.period(level, year, index)
        except FiscalError as err:
            if err.code == "INVALID_ARGUMENT":
                raise
            found = (err.details or {}).get("candidates", [])
            return {"status": "ambiguous" if found else "unknown", "period": None, "code": err.code, "candidates": found}
        # Compared as the set of days covered, not by picking one of the period's two end fields.
        last = end if ends == "inclusive" else end - 1
        same = (iso(start), last - start + 1) == (p["start"], p["days"])
        return {"status": "match" if same else "mismatch", "period": p, "code": None, "candidates": []}

    # Dimension -----------------------------------------------------------

    def label_columns(self) -> list[tuple[str, str]]:
        cols = []
        for name in sorted(self.schemes):
            for level in LEVELS:
                if level in self.schemes[name]["templates"]:
                    cols.append((name, level))
        return cols

    def counts_before(self, k: int) -> tuple[int, int, int]:
        """The quarters, regular periods and weeks of every supported fiscal year before position k (ADR-0042)."""
        if self._totals is None:
            self._totals = [(0, 0, 0)]
        while len(self._totals) <= k:
            j, acc = len(self._totals) - 1, self._totals[-1]
            # Counted without the span cache, which would hold every week of every year.
            weeks = len(self._week_spans(j))
            self._totals.append((acc[0] + self.count(j, "quarter"), acc[1] + self.count(j, "period"), acc[2] + weeks))
        return self._totals[k]

    def week_starts_after(self, after: int, to: int) -> int:
        """The number of days in (after, to] that fall on week.starts_on, counted one by one."""
        return sum(1 for o in range(after + 1, to + 1) if weekday_of(o) == self.week_start)

    def dimension(self, start: str, end_exclusive: str) -> list[dict]:
        s, e = parse_iso(start, "start"), parse_iso(end_exclusive, "end_exclusive")
        if e < s or e - s > CYCLE_DAYS:
            raise FiscalError("INVALID_ARGUMENT", "end_exclusive")
        if s == e:
            return []
        if self.find(s) is None:
            raise FiscalError("OUT_OF_RANGE", "start")
        if self.find(e - 1) is None:
            raise FiscalError("OUT_OF_RANGE", "end_exclusive")
        cid = calendar_id(self.definition)
        rows = []
        label_bytes = 0
        for o in range(s, e):
            loc = self.locate(iso(o))
            y, q, p, w = loc["year"], loc["quarter"], loc["period"], loc["week"]
            k = self.find(o)
            before = self.counts_before(k)
            q_start, p_start = parse_iso(q["start"]), parse_iso(p["start"])
            periods_in_quarter = sorted(
                x.start for x in self.spans(k, "period") if not self.is_special(k, x) and q_start <= x.start < parse_iso(q["end_exclusive"])
            )
            row = {
                "date": iso(o),
                "calendar_id": cid,
                "fiscal_year": y["year"],
                "quarter": q["index"],
                "period": p["index"],
                "week": w["index"],
                "day_of_year": loc["day_of_year"],
                "day_of_quarter": loc["day_of_quarter"],
                "day_of_period": loc["day_of_period"],
                "day_of_week": loc["day_of_week"],
                "year_start": y["start"],
                "year_last_day": y["last_day"],
                "quarter_start": q["start"],
                "quarter_last_day": q["last_day"],
                "period_start": p["start"],
                "period_last_day": p["last_day"],
                "week_start": w["start"],
                "week_last_day": w["last_day"],
                "year_has_extra_week": y["has_extra_week"],
                "period_has_extra_week": p["has_extra_week"],
                "week_is_extra_week": w["has_extra_week"],
                "period_of_quarter": periods_in_quarter.index(p_start) + 1,
                "week_of_quarter": 1 + self.week_starts_after(q_start, o),
                "week_of_period": 1 + self.week_starts_after(p_start, o),
                "year_seq": k + 1,
                "quarter_seq": before[0] + q["index"],
                "period_seq": before[1] + p["index"],
                "week_seq": before[2] + w["index"],
                "days_in_year": y["days"],
                "days_in_quarter": q["days"],
                "days_in_period": p["days"],
                "weeks_in_year": self.count(k, "week"),
            }
            for name, level in self.label_columns():
                try:
                    row[f"label_{name}_{level}"] = self.format(loc[level], name)["label"]
                except FiscalError as err:
                    assert err.code in ("ERA_NOT_DEFINED", "OUT_OF_RANGE")
                    row[f"label_{name}_{level}"] = None
            # ADR-0045: the names and labels of the label columns, at most 128 MiB over all days.
            label_bytes += sum(len((k + (v or "")).encode()) for k, v in row.items() if k.startswith("label_"))
            if label_bytes > 134_217_728:
                raise FiscalError("INVALID_ARGUMENT", "end_exclusive")
            rows.append(row)
        return rows

    def dimension_columns(self) -> list[str]:
        fixed = (
            "date calendar_id fiscal_year quarter period week day_of_year day_of_quarter day_of_period day_of_week "
            "year_start year_last_day quarter_start quarter_last_day period_start period_last_day week_start week_last_day "
            "year_has_extra_week period_has_extra_week week_is_extra_week "
            "period_of_quarter week_of_quarter week_of_period year_seq quarter_seq period_seq week_seq "
            "days_in_year days_in_quarter days_in_period weeks_in_year"
        ).split()
        return fixed + [f"label_{name}_{level}" for name, level in self.label_columns()]

    def dimension_csv(self, start: str, end_exclusive: str) -> str:
        rows = self.dimension(start, end_exclusive)

        def cell(v) -> str:
            if isinstance(v, bool):
                return "true" if v else "false"
            s = str(v)
            if any(c in s for c in ',"\r\n'):
                return '"' + s.replace('"', '""') + '"'
            return s

        header = self.dimension_columns()
        assert all(list(r) == header for r in rows)
        lines = [",".join(header)] + [",".join(cell(r[h]) for h in header) for r in rows]
        return "\n".join(lines) + "\n"


# Canonical form ----------------------------------------------------------


_ESCAPES = {'"': '\\"', "\\": "\\\\", "\b": "\\b", "\f": "\\f", "\n": "\\n", "\r": "\\r", "\t": "\\t"}


def _json_string(s: str) -> str:
    out = []
    for c in s:
        if c in _ESCAPES:
            out.append(_ESCAPES[c])
        elif ord(c) < 0x20:
            out.append("\\u%04x" % ord(c))
        else:
            out.append(c)
    return '"' + "".join(out) + '"'


def _serialise(v) -> str:
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, str):
        return _json_string(v)
    if isinstance(v, list):
        return "[" + ",".join(_serialise(x) for x in v) + "]"
    assert isinstance(v, dict), type(v)
    items = sorted(v.items(), key=lambda kv: kv[0].encode("utf-8"))
    return "{" + ",".join(_json_string(k) + ":" + _serialise(x) for k, x in items) + "}"


def canonical(definition: dict) -> str:
    """Absent or null `exceptions` is left out, so a definition without exceptions keeps its 0.1.0 canonical form."""
    d = copy.deepcopy(definition)
    d.pop("$schema", None)
    # special_periods: null means absent, and the canonical form leaves an absent one out.
    subs = [d["subdivision"]]
    for entry in (d.get("exceptions") or {}).get("history", []):
        subs.append(entry["subdivision"])
        if entry.get("transition"):
            subs.append(entry["transition"]["subdivision"])
    for sub in subs:
        if "special_periods" in sub and sub["special_periods"] is None:
            del sub["special_periods"]
    if d["year"]["type"] == "fixed_date":
        d["year"].setdefault("short_month", None)
    if d.get("exceptions") is None:
        d.pop("exceptions", None)
    else:
        for entry in d["exceptions"]["history"]:
            if entry["year"]["type"] == "fixed_date":
                entry["year"].setdefault("short_month", None)
            entry.setdefault("transition", None)
    for sc in d["naming"]["schemes"].values():
        sc.setdefault("offset", 0)
        sc.setdefault("century_pivot", None)
    return _serialise(d)


def calendar_id(definition: dict) -> str:
    return hashlib.sha256(canonical(definition).encode("utf-8")).hexdigest()[:16]
