# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Fiscal calendar engine: compute any fiscal calendar from a JSON definition.

Every computation happens in the Rust core. This module only converts Python
values to the core's JSON API and back, so results are identical to the Rust
crate and the npm package. The definition format and operations are specified
at https://github.com/Karthik-beta/fiscalclock/tree/main/spec.
"""

from __future__ import annotations

import datetime as _dt
import json as _json
import re as _re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal, Optional, Protocol, TypedDict, Union, cast, final

from . import _fiscalclock as _core

__all__ = [
    "ArrowColumn",
    "Candidate",
    "CheckAmbiguous",
    "CheckCompared",
    "CheckCounts",
    "CheckLabelRow",
    "CheckPeriodRow",
    "CheckResult",
    "CheckRow",
    "CheckRowResult",
    "CheckUnknown",
    "DateLike",
    "Description",
    "DimensionRow",
    "ErrorCode",
    "ErrorDetails",
    "ErrorObject",
    "Explanation",
    "ExplainStep",
    "FiscalCalendar",
    "FiscalclockError",
    "InferCandidate",
    "InferDivergence",
    "InferResult",
    "InferredDefinition",
    "Level",
    "LocateColumns",
    "Location",
    "Period",
    "PeriodJson",
    "PeriodRef",
    "RuleConflict",
    "ToDate",
    "ValidateErrors",
    "ValidateOk",
    "ValidateResult",
    "call_json",
    "infer",
    "infer_json",
    "validate",
    "validate_json",
]

__version__ = "0.7.0rc1"

Level = Literal["year", "quarter", "period", "week"]
"""A level of the fiscal hierarchy."""

ErrorCode = Literal[
    "INVALID_JSON",
    "UNKNOWN_FIELD",
    "MISSING_FIELD",
    "INVALID_TYPE",
    "INVALID_VALUE",
    "UNSUPPORTED_SPEC_VERSION",
    "UNSUPPORTED_FEATURE",
    "UNSUPPORTED_COMBINATION",
    "WEEKS_SUM_MISMATCH",
    "QUARTERS_SUM_MISMATCH",
    "EXTRA_WEEK_MISSING",
    "EXTRA_WEEK_OUT_OF_RANGE",
    "SHORT_MONTH_POLICY_MISSING",
    "SUBDIVISION_YEAR_MISMATCH",
    "TABLE_NOT_INCREASING",
    "STUB_WITHOUT_FIXED_YEAR",
    "STUB_OUT_OF_BOUNDS",
    "RULE_CONFLICT",
    "ERA_NOT_DEFINED",
    "EXCEPTIONS_OVERLAP",
    "CHANGE_NOT_ON_BOUNDARY",
    "DEFAULT_SCHEME_MISSING",
    "INVALID_TEMPLATE",
    "CENTURY_PIVOT_MISSING",
    "YEAR_NUMBER_COLLISION",
    "MAJORITY_TIE",
    "INVALID_DATE",
    "TIMESTAMP_REJECTED",
    "INVALID_ARGUMENT",
    "OUT_OF_RANGE",
    "PERIOD_NOT_FOUND",
    "LEVEL_NOT_NESTED",
    "SCHEME_NOT_FOUND",
    "TEMPLATE_MISSING",
    "LABEL_NOT_RECOGNISED",
    "AMBIGUOUS_LABEL",
    "INTERNAL",
]
"""A stable error code from the catalogue in ``spec/api-v1.md``."""

DateLike = Union[_dt.date, str]
"""An exact ``datetime.date`` or an ISO ``YYYY-MM-DD`` string."""


class _ArrowArray(Protocol):
    def __arrow_c_array__(self) -> tuple[object, object]: ...


class _ArrowStream(Protocol):
    def __arrow_c_stream__(self) -> object: ...


ArrowColumn = Union[_ArrowArray, _ArrowStream]
"""A Polars ``Series`` or a pyarrow ``Array`` or ``ChunkedArray`` of dates. Any
other object with the Arrow PyCapsule Interface fits the type, but has to be
converted to one of these first."""


class LocateColumns(Protocol):
    """The result of ``locate_arrow``: a Polars ``DataFrame`` for a ``Series``,
    otherwise a pyarrow ``Table``."""

    def __arrow_c_stream__(self, requested_schema: Optional[object] = None) -> object: ...


class PeriodJson(TypedDict):
    """A Period as the core's JSON gives it, with dates as ISO strings."""

    level: Level
    year: int
    index: Optional[int]
    start: str
    end_exclusive: str
    last_day: str
    days: int
    weeks: Optional[int]
    has_extra_week: bool


class _PeriodCoordinates(TypedDict):
    level: Level
    year: int


class PeriodRef(_PeriodCoordinates, total=False):
    """A period's coordinates; ``index`` is omitted or ``None`` for a year."""

    index: Optional[int]


class Candidate(TypedDict):
    """One period an ambiguous label could denote."""

    period: PeriodJson
    scheme: str
    level: Level


class CheckLabelRow(TypedDict):
    """A row of ``check`` that names its period by a label."""

    label: str
    start: DateLike
    end: DateLike


class _CheckPeriodRow(TypedDict):
    level: Level
    year: int
    start: DateLike
    end: DateLike


class CheckPeriodRow(_CheckPeriodRow, total=False):
    """A row of ``check`` that names its period by coordinates; ``index`` is
    omitted or ``None`` for a year."""

    index: Optional[int]


CheckRow = Union[CheckLabelRow, CheckPeriodRow]


@final
class CheckCompared(TypedDict):
    """The row names ``period``, and its bounds are the period's (``match``) or
    differ from them (``mismatch``)."""

    status: Literal["match", "mismatch"]
    period: PeriodJson
    code: None
    candidates: list[Candidate]


@final
class CheckUnknown(TypedDict):
    """The row's label or coordinates denote no period; ``code`` says why."""

    status: Literal["unknown"]
    period: None
    code: Literal["LABEL_NOT_RECOGNISED", "OUT_OF_RANGE", "PERIOD_NOT_FOUND"]
    candidates: list[Candidate]


@final
class CheckAmbiguous(TypedDict):
    """The row's label denotes more than one period: every one is in ``candidates``."""

    status: Literal["ambiguous"]
    period: None
    code: Literal["AMBIGUOUS_LABEL"]
    candidates: list[Candidate]


CheckRowResult = Union[CheckCompared, CheckUnknown, CheckAmbiguous]


class CheckCounts(TypedDict):
    """The number of rows with each status."""

    match: int
    mismatch: int
    unknown: int
    ambiguous: int


class CheckResult(TypedDict):
    """The result of ``check``: one result per row, in the order of the rows."""

    rows: list[CheckRowResult]
    counts: CheckCounts


class RuleConflict(TypedDict):
    """One fiscal year in which an ``anchored`` subdivision's rules conflict."""

    start: str
    end_exclusive: str
    subdivision_end_exclusive: Optional[str]
    """``None`` when that day would be after 9999-12-31."""


@final
class _CandidatesDetails(TypedDict):
    candidates: list[Candidate]


@final
class _YearNumbersDetails(TypedDict):
    years: list[int]


@final
class _RuleConflictDetails(TypedDict):
    years: list[RuleConflict]


ErrorDetails = Union[_CandidatesDetails, _YearNumbersDetails, _RuleConflictDetails]
"""``candidates`` comes with ``AMBIGUOUS_LABEL``; ``years`` with
``YEAR_NUMBER_COLLISION`` and ``MAJORITY_TIE`` as numbers, and with
``RULE_CONFLICT`` as fiscal years identified by dates. Every other code has
``None``."""


class ErrorObject(TypedDict):
    """One error from the core."""

    code: ErrorCode
    path: str
    message: str
    hint: Optional[str]
    details: Optional[ErrorDetails]


@final
class ValidateOk(TypedDict):
    """The result of ``validate`` for a valid definition."""

    ok: Literal[True]
    calendar_id: str
    canonical: str


@final
class ValidateErrors(TypedDict):
    """The result of ``validate`` for an invalid definition."""

    errors: list[ErrorObject]


ValidateResult = Union[ValidateOk, ValidateErrors]


class ExplainStep(TypedDict):
    """One step of ``explain``. ``rule`` and ``result`` are English for people;
    the wording may change in any release."""

    level: Level
    rule: str
    result: str


class Explanation(TypedDict):
    """The result of ``explain``."""

    date: str
    calendar_id: str
    steps: list[ExplainStep]


class Description(TypedDict):
    """The result of ``describe``. ``description`` is one paragraph of English
    for people; the wording may change in any release."""

    calendar_id: str
    description: str


class _Start(TypedDict):
    month: int
    day: int


class _FixedDateYear(TypedDict):
    type: Literal["fixed_date"]
    start: _Start
    short_month: None


class _Anchor(TypedDict):
    edge: Literal["end"]
    month: int
    day: Literal["last"]
    rule: Literal["last", "nearest"]


class _WeekBasedYear(TypedDict):
    type: Literal["week_based"]
    anchor: _Anchor


class _Week(TypedDict):
    starts_on: Literal["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
    numbering: Literal["contains_start"]


class _CalendarMonths(TypedDict):
    type: Literal["calendar_months"]
    month_start_day: int
    quarters: list[int]


class _ExtraWeek(TypedDict):
    period: int


class _WeekPattern(TypedDict):
    type: Literal["week_pattern"]
    periods: list[int]
    quarters: list[int]
    extra_week: _ExtraWeek


class _Templates(TypedDict):
    year: str


class _Scheme(TypedDict):
    year_number: Literal["end", "majority"]
    offset: int
    century_pivot: None
    templates: _Templates


class _Naming(TypedDict):
    default: str
    schemes: dict[str, _Scheme]


class InferredDefinition(TypedDict):
    """A complete definition of one of the shapes ``infer`` covers."""

    spec_version: Literal[1]
    year: Union[_FixedDateYear, _WeekBasedYear]
    week: _Week
    subdivision: Union[_CalendarMonths, _WeekPattern]
    naming: _Naming


class InferDivergence(TypedDict):
    """The first day that ends a period at ``level`` in only one of this
    candidate and the first one; ``this_candidate`` says in which."""

    date: str
    level: Literal["year", "quarter", "period"]
    this_candidate: bool


class InferCandidate(TypedDict):
    """One definition that gives every known date. The fields of ``definition``
    that ``undetermined`` lists are placeholders for you to decide."""

    definition: InferredDefinition
    undetermined: list[Literal["naming", "subdivision", "subdivision.extra_week.period", "week.starts_on"]]
    diverges: Optional[InferDivergence]


class InferResult(TypedDict):
    """The result of ``infer``."""

    candidates: list[InferCandidate]


class _DimensionColumns(TypedDict):
    date: str
    calendar_id: str
    fiscal_year: int
    quarter: int
    period: int
    week: int
    day_of_year: int
    day_of_quarter: int
    day_of_period: int
    day_of_week: int
    year_start: str
    year_last_day: str
    quarter_start: str
    quarter_last_day: str
    period_start: str
    period_last_day: str
    week_start: str
    week_last_day: str
    year_has_extra_week: bool
    period_has_extra_week: bool
    week_is_extra_week: bool
    period_of_quarter: int
    week_of_quarter: int
    week_of_period: int
    year_seq: int
    quarter_seq: int
    period_seq: int
    week_seq: int
    days_in_year: int
    days_in_quarter: int
    days_in_period: int
    weeks_in_year: int


if TYPE_CHECKING:
    # PEP 728 extra items: pyright reads the label columns as Optional[str].
    # mypy 2.3.1 does not support extra_items and reads only the fixed
    # columns; with it, read a label column with row.get(name).
    from typing_extensions import TypedDict as _OpenTypedDict

    class DimensionRow(_DimensionColumns, _OpenTypedDict, extra_items=Optional[str]):  # type: ignore[call-arg]
        """One row of ``dimension``."""

else:

    class DimensionRow(_DimensionColumns):
        """One row of ``dimension``: the fixed columns of ``spec/api-v1.md``, then
        one ``label_<scheme>_<level>`` column per template.

        The definition's naming schemes name the label columns, so they are
        open extra keys whose values are ``str``, or ``None`` when a label
        cannot be formatted. At run time a row is a plain ``dict``.
        """


class FiscalclockError(ValueError):
    """An error from the core, with its stable ``code`` and JSON ``path``.

    ``errors`` holds every error reported; validation can report several, and
    the other attributes describe the first.
    """

    def __init__(self, errors: list[ErrorObject]) -> None:
        self.errors: list[ErrorObject] = errors
        first = errors[0]
        self.code: ErrorCode = first["code"]
        self.path: str = first["path"]
        self.message: str = first["message"]
        self.hint: Optional[str] = first.get("hint")
        self.details: Optional[ErrorDetails] = first.get("details")
        text = f"{self.code} at {self.path or '(whole input)'}: {self.message}"
        if self.hint:
            text += f" (hint: {self.hint})"
        if len(errors) > 1:
            text += f"; and {len(errors) - 1} more"
        super().__init__(text)

    def __reduce__(self) -> tuple[Any, ...]:
        # The default rebuilds from ``args``, the message text, not the errors.
        return (type(self), (self.errors,), self.__dict__)


@dataclass(frozen=True)
class Period:
    """A fiscal period: the half-open interval ``[start, end_exclusive)``."""

    level: Level
    year: int
    index: Optional[int]
    start: _dt.date
    end_exclusive: _dt.date
    last_day: _dt.date
    days: int
    weeks: Optional[int]
    has_extra_week: bool

    @classmethod
    def _from_json(cls, v: dict[str, Any]) -> Period:
        return cls(
            level=v["level"],
            year=v["year"],
            index=v["index"],
            start=_dt.date.fromisoformat(v["start"]),
            end_exclusive=_dt.date.fromisoformat(v["end_exclusive"]),
            last_day=_dt.date.fromisoformat(v["last_day"]),
            days=v["days"],
            weeks=v["weeks"],
            has_extra_week=v["has_extra_week"],
        )


@dataclass(frozen=True)
class Location:
    """Where a date falls at every level."""

    date: _dt.date
    year: Period
    quarter: Period
    period: Period
    week: Period
    day_of_year: int
    day_of_quarter: int
    day_of_period: int
    day_of_week: int

    @classmethod
    def _from_json(cls, v: dict[str, Any]) -> Location:
        return cls(
            date=_dt.date.fromisoformat(v["date"]),
            year=Period._from_json(v["year"]),
            quarter=Period._from_json(v["quarter"]),
            period=Period._from_json(v["period"]),
            week=Period._from_json(v["week"]),
            day_of_year=v["day_of_year"],
            day_of_quarter=v["day_of_quarter"],
            day_of_period=v["day_of_period"],
            day_of_week=v["day_of_week"],
        )


@dataclass(frozen=True)
class ToDate:
    """The period containing a date, and its part from its first day up to that date."""

    period: Period
    start: _dt.date
    end_exclusive: _dt.date
    days: int

    @classmethod
    def _from_json(cls, v: dict[str, Any]) -> ToDate:
        return cls(
            period=Period._from_json(v["period"]),
            start=_dt.date.fromisoformat(v["start"]),
            end_exclusive=_dt.date.fromisoformat(v["end_exclusive"]),
            days=v["days"],
        )


_LONE_SURROGATE = _re.compile(r"[\ud800-\udfff]")


def _unsupported(value: Any) -> Any:
    # json.dumps serialises only dict, so other mappings are converted here.
    if isinstance(value, Mapping):
        return dict(value)
    return {"unsupported_type": type(value).__name__}


def _json_text(value: Any, separators: Optional[tuple[str, str]] = None) -> str:
    # A value JSON cannot carry becomes {"unsupported_type": ...}, which the
    # core reports at its path. Input JSON cannot represent at all (a cycle, a
    # key that is not a string) becomes empty text, which the core rejects at
    # path "". A lone surrogate cannot cross into Rust as UTF-8, so
    # _core_text changes it and the core reports it.
    try:
        text = _json.dumps(value, ensure_ascii=False, separators=separators, default=_unsupported)
    except (TypeError, ValueError, RecursionError):
        return ""
    return _core_text(text)


def _core_text(text: str) -> str:
    # PyO3 raises UnicodeEncodeError for a lone surrogate, so every string
    # that goes to the core as text is changed first. A \uXXXX escape would
    # merge with a neighbouring backslash or escape into valid JSON. U+0000
    # is invalid JSON wherever it stands, so the core reports invalid JSON,
    # or an unknown operation name.
    return _LONE_SURROGATE.sub("\x00", text)


def _definition_text(definition: Union[str, Mapping[str, Any]]) -> str:
    if isinstance(definition, str):
        return _core_text(definition)
    # Bytes, sets and other objects have no JSON form. JSON null makes the core
    # report that the definition is not an object, as it does for a list.
    if not isinstance(definition, (Mapping, list, tuple, int, float)):
        definition = None
    return _json_text(definition, separators=(",", ":"))


def _raise_if_errors(out: Any) -> Any:
    if isinstance(out, dict) and "errors" in out:
        raise FiscalclockError(out["errors"])
    return out


def _date_arg(value: Any, name: str) -> Any:
    # datetime.datetime is a subclass of date, and pandas Timestamp a subclass
    # of datetime, so this check must come before any date check.
    if isinstance(value, _dt.datetime):
        raise FiscalclockError(_json.loads(_core.timestamp_rejected(name))["errors"])
    if type(value) is _dt.date:
        return value.isoformat()
    # Strings and anything else go to the core, which reports INVALID_DATE or
    # INVALID_ARGUMENT for them, so the error matches the other languages.
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return {"unsupported_type": type(value).__name__}


def _dates_arg(values: Any, name: str) -> Any:
    # A string is a sequence too; it and anything else that is not a list goes
    # to the core, which reports it at `name`.
    if isinstance(values, Sequence) and not isinstance(values, (str, bytes)):
        return [_date_arg(v, f"{name}[{i}]") for i, v in enumerate(values)]
    return _date_arg(values, name)


def _check_row_arg(row: Any, path: str) -> Any:
    # As for a period: the core reads only these keys, and reports a row that
    # is not a mapping at `path`.
    if not isinstance(row, Mapping):
        return row
    out = {k: row[k] for k in ("label", "level", "year", "index", "start", "end") if k in row}
    for k in ("start", "end"):
        if k in out:
            out[k] = _date_arg(out[k], f"{path}.{k}")
    return out


def _period_arg(period: Union[Period, PeriodRef]) -> Any:
    if isinstance(period, Period):
        return {"level": period.level, "year": period.year, "index": period.index}
    # The core reads only these keys, so other values, such as dates, need not
    # serialise. Anything that is not a mapping goes to the core, which reports
    # it at "period".
    value: object = period
    if isinstance(value, Mapping):
        mapping = cast("Mapping[str, object]", value)
        return {k: mapping[k] for k in ("level", "year", "index") if k in mapping}
    return value


def validate(definition: Union[str, Mapping[str, Any]]) -> ValidateResult:
    """Validates a definition.

    Returns ``{"ok": True, "calendar_id": ..., "canonical": ...}`` or
    ``{"errors": [...]}``; it does not raise for an invalid definition.
    """
    return cast(ValidateResult, _json.loads(_core.validate(_definition_text(definition))))


def validate_json(definition: str) -> str:
    """Validates definition text and returns the core's JSON unchanged."""
    return _core.validate(_core_text(definition))


def call_json(definition: str, op: str, args: str) -> str:
    """Runs one operation on JSON text and returns the core's JSON unchanged."""
    return _core.call(_core_text(definition), _core_text(op), _core_text(args))


def infer(year_ends: Sequence[DateLike], quarter_ends: Sequence[DateLike] = ()) -> InferResult:
    """The definitions that fit the known last days of fiscal years and quarters.

    Every candidate gives every date. Its ``undetermined`` fields are
    placeholders that the dates cannot decide, so decide them before use.
    """
    out = _json.loads(infer_json(_json_text({
        "year_ends": _dates_arg(year_ends, "year_ends"),
        "quarter_ends": _dates_arg(quarter_ends, "quarter_ends"),
    })))
    return cast(InferResult, _raise_if_errors(out))


def infer_json(args: str) -> str:
    """Runs ``infer`` on JSON arguments and returns the core's JSON unchanged."""
    return _core.infer(_core_text(args))


class FiscalCalendar:
    """A calendar built from a validated definition.

    Raises ``FiscalclockError`` if the definition is invalid. The definition is
    a JSON string or a mapping that serialises to the same JSON.
    """

    __slots__ = ("_cal",)

    def __init__(self, definition: Union[str, Mapping[str, Any]]) -> None:
        cal, errors = _core.Calendar.build(_definition_text(definition))
        if errors is not None:
            raise FiscalclockError(_json.loads(errors)["errors"])
        self._cal = cast(_core.Calendar, cal)

    @property
    def calendar_id(self) -> str:
        """The first 16 hex digits of the SHA-256 of the canonical form."""
        return self._cal.calendar_id

    @property
    def canonical_json(self) -> str:
        """The canonical form of the definition."""
        return self._cal.canonical_json

    def call_json(self, op: str, args: str) -> str:
        """Runs operation ``op`` with JSON arguments; returns the core's JSON unchanged."""
        return self._cal.call_json(_core_text(op), _core_text(args))

    def _call(self, op: str, args: dict[str, Any]) -> Any:
        out = _json.loads(self._cal.call_json(op, _json_text(args)))
        return _raise_if_errors(out)

    def locate(self, date: DateLike) -> Location:
        """The year, quarter, period and week containing ``date``."""
        return Location._from_json(self._call("locate", {"date": _date_arg(date, "date")}))

    def locate_arrow(self, dates: ArrowColumn) -> LocateColumns:
        """``locate`` for every date of a Polars or pyarrow column of type date32.

        The result is a table of the same library, with one row per date, in order.
        A null date gives a row of nulls. The first date that fails raises
        ``FiscalclockError`` with the path ``dates[i]``, where ``i`` is its row.
        One call takes at most 10,000,000 rows.
        """
        from ._arrow import locate_column

        return cast(LocateColumns, locate_column(self._cal, dates))

    def period(self, level: Level, year: int, index: Optional[int] = None) -> Period:
        """The period with coordinates ``(level, year, index)``; ``index`` is omitted for a year."""
        args: dict[str, Any] = {"level": level, "year": year}
        if index is not None:
            args["index"] = index
        return Period._from_json(self._call("period", args))

    def shift(self, period: Union[Period, PeriodRef], n: int) -> Period:
        """The period ``n`` steps away at the same level."""
        return Period._from_json(self._call("shift", {"period": _period_arg(period), "n": n}))

    def parent(self, period: Union[Period, PeriodRef]) -> Period:
        """The enclosing period one level up."""
        return Period._from_json(self._call("parent", {"period": _period_arg(period)}))

    def children(self, period: Union[Period, PeriodRef], level: Level) -> list[Period]:
        """The periods at ``level`` inside ``period``, in order."""
        out = self._call("children", {"period": _period_arg(period), "level": level})
        return [Period._from_json(p) for p in out]

    def years(self, first: int, last: int) -> list[Period]:
        """The fiscal years numbered ``first`` to ``last`` inclusive."""
        return [Period._from_json(p) for p in self._call("years", {"from": first, "to": last})]

    def format(self, period: Union[Period, PeriodRef], scheme: Optional[str] = None) -> str:
        """The label of ``period`` under ``scheme``, or the default scheme."""
        args: dict[str, Any] = {"period": _period_arg(period)}
        if scheme is not None:
            args["scheme"] = scheme
        return cast(str, self._call("format", args)["label"])

    def parse(self, label: str) -> Period:
        """The period a label names. Raises with code ``AMBIGUOUS_LABEL`` when several match."""
        return Period._from_json(self._call("parse", {"label": label}))

    def dimension(self, start: DateLike, end_exclusive: DateLike) -> list[DimensionRow]:
        """One row per day in ``[start, end_exclusive)``, with dates as ISO strings."""
        return cast(list[DimensionRow], self._call(
            "dimension",
            {"start": _date_arg(start, "start"), "end_exclusive": _date_arg(end_exclusive, "end_exclusive")},
        ))

    def dimension_csv(self, start: DateLike, end_exclusive: DateLike) -> str:
        """The rows of ``dimension`` as RFC 4180 CSV text."""
        return cast(str, self._call(
            "dimension_csv",
            {"start": _date_arg(start, "start"), "end_exclusive": _date_arg(end_exclusive, "end_exclusive")},
        ))

    def overlapping(self, level: Level, start: DateLike, end_exclusive: DateLike) -> list[Period]:
        """The periods at ``level`` that share a day with ``[start, end_exclusive)``, in order."""
        out = self._call("overlapping", {
            "level": level,
            "start": _date_arg(start, "start"),
            "end_exclusive": _date_arg(end_exclusive, "end_exclusive"),
        })
        return [Period._from_json(p) for p in out]

    def to_date(self, level: Level, date: DateLike) -> ToDate:
        """The period at ``level`` containing ``date``, and its range up to and including ``date``."""
        return ToDate._from_json(self._call("to_date", {"level": level, "date": _date_arg(date, "date")}))

    def trailing(self, level: Level, date: DateLike, n: int) -> list[Period]:
        """The ``n`` periods at ``level`` ending with the one containing ``date``, oldest first."""
        out = self._call("trailing", {"level": level, "date": _date_arg(date, "date"), "n": n})
        return [Period._from_json(p) for p in out]

    def check(self, rows: Sequence[CheckRow], ends: Literal["inclusive", "exclusive"]) -> CheckResult:
        """Compares the start and end of each row with the period the row names.

        ``ends`` says whether each row's ``end`` is the period's last day
        (``"inclusive"``) or the day after it (``"exclusive"``). It has no
        default. A label that denotes no period, or several, is a result, not
        an exception.
        """
        values: Any = rows
        if isinstance(rows, Sequence) and not isinstance(rows, (str, bytes)):
            values = [_check_row_arg(row, f"rows[{i}]") for i, row in enumerate(rows)]
        return cast(CheckResult, self._call("check", {"ends": ends, "rows": values}))

    def explain(self, date: DateLike) -> Explanation:
        """The rules applied to locate ``date``, step by step."""
        return cast(Explanation, self._call("explain", {"date": _date_arg(date, "date")}))

    def describe(self) -> Description:
        """The whole definition as one paragraph of English, for a person to confirm."""
        return cast(Description, self._call("describe", {}))
