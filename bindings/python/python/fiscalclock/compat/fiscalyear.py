# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""The classes of the ``fiscalyear`` package, computed by fiscalclock.

``calendar(start_year, start_month, start_day)`` returns a ``Calendar`` whose
``FiscalYear``, ``FiscalQuarter``, ``FiscalMonth``, ``FiscalDay`` and
``FiscalDate`` belong to that calendar. There is no global calendar, no clock
and no time of day. ADR-0049 lists every difference from fiscalyear 0.4.0:
https://github.com/Karthik-beta/fiscalclock/wiki/ADR-0049-fiscalyear-compatibility-module
"""

from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass
from typing import ClassVar, Literal, NoReturn, Optional, TypeVar, Union, cast, final

from .. import ErrorCode, FiscalCalendar, FiscalclockError, Location, _date_arg

__all__ = [
    "Calendar",
    "FiscalDate",
    "FiscalDay",
    "FiscalMonth",
    "FiscalQuarter",
    "FiscalYear",
    "StartYear",
    "calendar",
]

StartYear = Literal["previous", "same"]
"""The calendar year in which fiscal year N starts: N - 1 or N."""

_ONE_DAY = _dt.timedelta(days=1)
_ClassT = TypeVar("_ClassT", bound=type)


def _error(code: ErrorCode, path: str, message: str) -> FiscalclockError:
    return FiscalclockError([{"code": code, "path": path, "message": message, "hint": None, "details": None}])


class _Bound:
    """Something that belongs to one calendar, held by a subclass made for it."""

    _calendar: ClassVar[Optional[Calendar]] = None

    def _owner(self) -> Calendar:
        if self._calendar is None:
            name = type(self).__name__
            raise _error("INVALID_ARGUMENT", "", f"use calendar(...).{name}, which belongs to a calendar")
        return self._calendar


class _Span(_Bound):
    """A run of whole days, half-open: ``[start, end_exclusive)``."""

    def _bounds(self) -> tuple[_dt.date, _dt.date]:
        raise NotImplementedError

    def __post_init__(self) -> None:
        self._bounds()  # rejects a year or an index that does not exist

    def _date(self, date: _dt.date) -> FiscalDate:
        return self._owner().FiscalDate(date.year, date.month, date.day)

    @property
    def start(self) -> FiscalDate:
        """The first day."""
        return self._date(self._bounds()[0])

    @property
    def end(self) -> FiscalDate:
        """The last day."""
        return self._date(self._bounds()[1] - _ONE_DAY)

    @property
    def end_exclusive(self) -> FiscalDate:
        """The day after the last day."""
        return self._date(self._bounds()[1])

    def __contains__(self, item: Union[_dt.date, FiscalYear, FiscalQuarter, FiscalMonth, FiscalDay]) -> bool:
        start, end_exclusive = self._bounds()
        if isinstance(item, _Span):
            first, after = item._bounds()
            return start <= first and after <= end_exclusive
        _date_arg(item, "item")  # raises TIMESTAMP_REJECTED for a datetime
        return start <= item < end_exclusive


@dataclass(frozen=True, order=True, repr=False)
class FiscalYear(_Span):
    """A fiscal year."""

    fiscal_year: int

    def _bounds(self) -> tuple[_dt.date, _dt.date]:
        p = self._owner()._engine.period("year", self.fiscal_year)
        return p.start, p.end_exclusive

    def __repr__(self) -> str:
        return f"FiscalYear({self.fiscal_year})"

    def __str__(self) -> str:
        return f"FY{self.fiscal_year}"

    @property
    def prev_fiscal_year(self) -> FiscalYear:
        return type(self)(self.fiscal_year - 1)

    @property
    def next_fiscal_year(self) -> FiscalYear:
        return type(self)(self.fiscal_year + 1)

    @property
    def q1(self) -> FiscalQuarter:
        return self._owner().FiscalQuarter(self.fiscal_year, 1)

    @property
    def q2(self) -> FiscalQuarter:
        return self._owner().FiscalQuarter(self.fiscal_year, 2)

    @property
    def q3(self) -> FiscalQuarter:
        return self._owner().FiscalQuarter(self.fiscal_year, 3)

    @property
    def q4(self) -> FiscalQuarter:
        return self._owner().FiscalQuarter(self.fiscal_year, 4)

    @property
    def isleap(self) -> bool:
        """Whether the year contains 29 February."""
        start, end_exclusive = self._bounds()
        # No calendar() year starts on 29 February, so only a leap day makes 366.
        return (end_exclusive - start).days == 366


@dataclass(frozen=True, order=True, repr=False)
class FiscalQuarter(_Span):
    """A quarter of a fiscal year, 1 to 4."""

    fiscal_year: int
    fiscal_quarter: int

    def _bounds(self) -> tuple[_dt.date, _dt.date]:
        p = self._owner()._engine.period("quarter", self.fiscal_year, self.fiscal_quarter)
        return p.start, p.end_exclusive

    def __repr__(self) -> str:
        return f"FiscalQuarter({self.fiscal_year}, {self.fiscal_quarter})"

    def __str__(self) -> str:
        return f"FY{self.fiscal_year} Q{self.fiscal_quarter}"

    def _shift(self, n: int) -> FiscalQuarter:
        p = self._owner()._engine.shift(
            {"level": "quarter", "year": self.fiscal_year, "index": self.fiscal_quarter}, n
        )
        return type(self)(p.year, cast(int, p.index))

    @property
    def prev_fiscal_quarter(self) -> FiscalQuarter:
        return self._shift(-1)

    @property
    def next_fiscal_quarter(self) -> FiscalQuarter:
        return self._shift(1)


@dataclass(frozen=True, order=True, repr=False)
class FiscalMonth(_Span):
    """A month of a fiscal year, 1 to 12; month 1 starts the year."""

    fiscal_year: int
    fiscal_month: int

    def _bounds(self) -> tuple[_dt.date, _dt.date]:
        p = self._owner()._engine.period("period", self.fiscal_year, self.fiscal_month)
        return p.start, p.end_exclusive

    def __repr__(self) -> str:
        return f"FiscalMonth({self.fiscal_year}, {self.fiscal_month})"

    def __str__(self) -> str:
        return f"FY{self.fiscal_year} FM{self.fiscal_month}"

    def _shift(self, n: int) -> FiscalMonth:
        p = self._owner()._engine.shift(
            {"level": "period", "year": self.fiscal_year, "index": self.fiscal_month}, n
        )
        return type(self)(p.year, cast(int, p.index))

    @property
    def prev_fiscal_month(self) -> FiscalMonth:
        return self._shift(-1)

    @property
    def next_fiscal_month(self) -> FiscalMonth:
        return self._shift(1)


@dataclass(frozen=True, order=True, repr=False)
class FiscalDay(_Span):
    """A day of a fiscal year, counted from 1."""

    fiscal_year: int
    fiscal_day: int

    def _bounds(self) -> tuple[_dt.date, _dt.date]:
        year = self._owner()._engine.period("year", self.fiscal_year)
        if not 1 <= self.fiscal_day <= year.days:
            raise _error("PERIOD_NOT_FOUND", "index", f"fiscal_day {self.fiscal_day} is out of range")
        start = year.start + _dt.timedelta(days=self.fiscal_day - 1)
        return start, start + _ONE_DAY

    def __repr__(self) -> str:
        return f"FiscalDay({self.fiscal_year}, {self.fiscal_day})"

    def __str__(self) -> str:
        return f"FY{self.fiscal_year} FD{self.fiscal_day}"

    @property
    def fiscal_quarter(self) -> int:
        return self.start.fiscal_quarter

    @property
    def fiscal_month(self) -> int:
        return self.start.fiscal_month

    @property
    def prev_fiscal_day(self) -> FiscalDay:
        if self.fiscal_day > 1:
            return type(self)(self.fiscal_year, self.fiscal_day - 1)
        year = self._owner()._engine.period("year", self.fiscal_year - 1)
        return type(self)(year.year, year.days)

    @property
    def next_fiscal_day(self) -> FiscalDay:
        if self.fiscal_day < self._owner()._engine.period("year", self.fiscal_year).days:
            return type(self)(self.fiscal_year, self.fiscal_day + 1)
        return type(self)(self.fiscal_year + 1, 1)


class FiscalDate(_dt.date, _Bound):
    """A ``datetime.date`` that knows where it falls in its calendar."""

    @classmethod
    def today(cls) -> NoReturn:
        """Always raises: ``datetime.date.today`` would read the clock."""
        raise _error("INVALID_ARGUMENT", "", "today() reads the clock; make a FiscalDate from your own date")

    def _location(self) -> Location:
        return self._owner()._engine.locate(self.isoformat())

    @property
    def fiscal_year(self) -> int:
        return self._location().year.year

    @property
    def fiscal_quarter(self) -> int:
        return cast(int, self._location().quarter.index)

    @property
    def fiscal_month(self) -> int:
        return cast(int, self._location().period.index)

    @property
    def fiscal_day(self) -> int:
        return self._location().day_of_year

    def _year(self) -> FiscalYear:
        return self._owner().FiscalYear(self.fiscal_year)

    def _quarter(self) -> FiscalQuarter:
        return self._owner().FiscalQuarter(self.fiscal_year, self.fiscal_quarter)

    def _month(self) -> FiscalMonth:
        return self._owner().FiscalMonth(self.fiscal_year, self.fiscal_month)

    def _day(self) -> FiscalDay:
        return self._owner().FiscalDay(self.fiscal_year, self.fiscal_day)

    @property
    def prev_fiscal_year(self) -> FiscalYear:
        return self._year().prev_fiscal_year

    @property
    def next_fiscal_year(self) -> FiscalYear:
        return self._year().next_fiscal_year

    @property
    def prev_fiscal_quarter(self) -> FiscalQuarter:
        return self._quarter().prev_fiscal_quarter

    @property
    def next_fiscal_quarter(self) -> FiscalQuarter:
        return self._quarter().next_fiscal_quarter

    @property
    def prev_fiscal_month(self) -> FiscalMonth:
        return self._month().prev_fiscal_month

    @property
    def next_fiscal_month(self) -> FiscalMonth:
        return self._month().next_fiscal_month

    @property
    def prev_fiscal_day(self) -> FiscalDay:
        return self._day().prev_fiscal_day

    @property
    def next_fiscal_day(self) -> FiscalDay:
        return self._day().next_fiscal_day


# Inside Calendar these names are its attributes, so the classes need other names.
_Year = FiscalYear
_Quarter = FiscalQuarter
_Month = FiscalMonth
_Day = FiscalDay
_Date = FiscalDate


@final
class Calendar:
    """One fiscal calendar and the classes that belong to it. Make it with ``calendar``."""

    FiscalYear: type[_Year]
    FiscalQuarter: type[_Quarter]
    FiscalMonth: type[_Month]
    FiscalDay: type[_Day]
    FiscalDate: type[_Date]

    def __init__(self, start_year: StartYear, start_month: int, start_day: int) -> None:
        if start_year not in ("previous", "same"):
            raise _error("INVALID_VALUE", "start_year", "'start_year' must be either 'previous' or 'same'")
        try:
            _dt.date(2001, start_month, start_day)  # a common year: 29 February is not a start day
        except (TypeError, ValueError) as error:
            raise _error("INVALID_VALUE", "start_day", str(error)) from None
        start: dict[str, object] = {"month": start_month, "day": start_day}
        year: dict[str, object] = {"type": "fixed_date", "start": start}
        if start_day >= 29:
            year["short_month"] = "clamp"
        self._engine = FiscalCalendar({
            "spec_version": 1,
            "year": year,
            "week": {"starts_on": "monday", "numbering": "contains_start"},  # weeks are not exposed
            "subdivision": {"type": "calendar_months", "month_start_day": start_day, "quarters": [3, 3, 3, 3]},
            "naming": {"default": "fy", "schemes": {"fy": {
                "year_number": "start",
                "offset": 1 if start_year == "previous" else 0,
                "templates": {"year": "FY{yyyy}"},
            }}},
        })
        self.FiscalYear = self._bind(_Year)
        self.FiscalQuarter = self._bind(_Quarter)
        self.FiscalMonth = self._bind(_Month)
        self.FiscalDay = self._bind(_Day)
        self.FiscalDate = self._bind(_Date)

    def _bind(self, base: _ClassT) -> _ClassT:
        # A class per calendar, not an instance field: date arithmetic rebuilds
        # a FiscalDate from year, month and day alone.
        return cast(_ClassT, type(base.__name__, (base,), {"_calendar": self, "__module__": __name__}))


def calendar(start_year: StartYear, start_month: int, start_day: int) -> Calendar:
    """The fiscal calendar that ``fiscalyear.setup_fiscal_calendar`` would set up.

    No argument has a default. fiscalyear's own defaults are
    ``("previous", 10, 1)``.
    """
    return Calendar(start_year, start_month, start_day)
