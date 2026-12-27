// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
using System.Diagnostics.CodeAnalysis;
using System.Globalization;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace Fiscalclock;

/// <summary>A level of the fiscal hierarchy.</summary>
[JsonConverter(typeof(LevelConverter))]
public enum Level
{
    Year,
    Quarter,
    Period,
    Week,
}

/// <summary>
/// A stable error code from the catalogue in spec/api-v1.md: <c>InvalidDate</c> is <c>INVALID_DATE</c> there.
/// </summary>
[JsonConverter(typeof(ErrorCodeConverter))]
public enum ErrorCode
{
    InvalidJson,
    UnknownField,
    MissingField,
    InvalidType,
    InvalidValue,
    UnsupportedSpecVersion,
    UnsupportedFeature,
    UnsupportedCombination,
    WeeksSumMismatch,
    QuartersSumMismatch,
    ExtraWeekMissing,
    ExtraWeekOutOfRange,
    ShortMonthPolicyMissing,
    SubdivisionYearMismatch,
    TableNotIncreasing,
    StubWithoutFixedYear,
    StubOutOfBounds,
    RuleConflict,
    EraNotDefined,
    ExceptionsOverlap,
    ChangeNotOnBoundary,
    DefaultSchemeMissing,
    InvalidTemplate,
    CenturyPivotMissing,
    YearNumberCollision,
    MajorityTie,
    InvalidDate,
    TimestampRejected,
    InvalidArgument,
    OutOfRange,
    PeriodNotFound,
    LevelNotNested,
    SchemeNotFound,
    TemplateMissing,
    LabelNotRecognised,
    AmbiguousLabel,
    Internal,
}

/// <summary>
/// A civil date: a <see cref="DateOnly"/>, or an ISO <c>YYYY-MM-DD</c> string, each converted implicitly. A
/// <see cref="DateTime"/> or <see cref="DateTimeOffset"/> does not convert, because its day depends on a time zone:
/// choose the zone, then use <see cref="DateOnly.FromDateTime"/>.
/// </summary>
public readonly record struct DateLike
{
    private DateLike(string? text) => Text = text;

    // The core checks the text, so a bad date gives the same error in every language.
    internal string? Text { get; }

    public static implicit operator DateLike(DateOnly date) => new(date.ToString("O", CultureInfo.InvariantCulture));

    public static implicit operator DateLike(string? iso) => new(iso);

    public override string ToString() => Text ?? "";
}

/// <summary>A fiscal period: the half-open interval from <c>Start</c> up to, but not including, <c>EndExclusive</c>.</summary>
/// <param name="Level">The period's level.</param>
/// <param name="Year">Fiscal year number under the default naming scheme.</param>
/// <param name="Index">1-based position within the fiscal year; null for a year.</param>
/// <param name="Start">The first day.</param>
/// <param name="EndExclusive">The day after the last day.</param>
/// <param name="LastDay">The day before <c>EndExclusive</c>.</param>
/// <param name="Days">Number of days.</param>
/// <param name="Weeks">Number of weeks, or null where periods are not made of whole weeks.</param>
/// <param name="HasExtraWeek">Whether it contains, or is, the extra week of a 53-week year.</param>
public sealed record Period(
    Level Level,
    int Year,
    int? Index,
    DateOnly Start,
    DateOnly EndExclusive,
    DateOnly LastDay,
    int Days,
    int? Weeks,
    bool HasExtraWeek);

/// <summary>The coordinates of a period. A <see cref="Period"/> converts to one implicitly.</summary>
public sealed record PeriodRef(Level Level, int Year, int? Index = null)
{
    // A null from code without nullable checks stays null, and the core reports it at "period".
    public static implicit operator PeriodRef(Period period) =>
        period is null ? null! : new PeriodRef(period.Level, period.Year, period.Index);
}

/// <summary>Where a date falls at every level. The <c>DayOf</c> values count from 1.</summary>
public sealed record Location(
    DateOnly Date,
    Period Year,
    Period Quarter,
    Period Period,
    Period Week,
    int DayOfYear,
    int DayOfQuarter,
    int DayOfPeriod,
    int DayOfWeek);

/// <summary>The period containing a date, and its part from its first day up to and including that date.</summary>
public sealed record ToDate(Period Period, DateOnly Start, DateOnly EndExclusive, int Days);

/// <summary>One step of <see cref="Explanation"/>. The English wording may change in any release.</summary>
public sealed record ExplainStep(Level Level, string Rule, string Result);

/// <summary>The rules applied to locate a date, step by step.</summary>
public sealed record Explanation(DateOnly Date, string CalendarId, IReadOnlyList<ExplainStep> Steps);

/// <summary>A definition as one paragraph of English, whose wording may change in any release.</summary>
public sealed record Description(
    string CalendarId,
    [property: JsonPropertyName("description")] string Text);

/// <summary>The first day that ends a period at <c>Level</c> in only one of this candidate and the first one.</summary>
public sealed record InferDivergence(DateOnly Date, Level Level, bool ThisCandidate);

/// <summary>One definition that gives every known date.</summary>
/// <param name="Definition">The complete definition, as JSON text.</param>
/// <param name="Undetermined">The paths in <c>Definition</c> whose values are placeholders for you to decide.</param>
/// <param name="Diverges">Where it first differs from the first candidate, or null.</param>
public sealed record InferCandidate(
    [property: JsonConverter(typeof(RawJsonConverter))] string Definition,
    IReadOnlyList<string> Undetermined,
    InferDivergence? Diverges);

/// <summary>The definitions that fit the known period ends.</summary>
public sealed record InferResult(IReadOnlyList<InferCandidate> Candidates);

/// <summary>One period an ambiguous label could denote.</summary>
public sealed record Candidate(Period Period, string Scheme, Level Level);

/// <summary>Which day the <c>End</c> of every row of <see cref="FiscalCalendar.Check"/> is.</summary>
public enum CheckEnds
{
    // Not 0, so that a value nobody set is an error from the core instead of a silent choice.
    /// <summary>The period's last day.</summary>
    Inclusive = 1,

    /// <summary>The day after the period's last day.</summary>
    Exclusive,
}

/// <summary>One row of a dataset: a period, named by a label or by its coordinates, and the bounds the dataset gives it.</summary>
public sealed record CheckRow
{
    /// <summary>A row that names its period by a label.</summary>
    public CheckRow(string label, DateLike start, DateLike end) => (Label, Start, End) = (label, start, end);

    /// <summary>A row that names its period by its coordinates.</summary>
    public CheckRow(PeriodRef period, DateLike start, DateLike end) => (Period, Start, End) = (period, start, end);

    /// <summary>The label, or null for a row with coordinates.</summary>
    public string? Label { get; }

    /// <summary>The coordinates, or null for a row with a label.</summary>
    public PeriodRef? Period { get; }

    /// <summary>The first day in the dataset.</summary>
    public DateLike Start { get; }

    /// <summary>The end in the dataset: the last day or the day after it, as <see cref="CheckEnds"/> says.</summary>
    public DateLike End { get; }
}

/// <summary>What <see cref="FiscalCalendar.Check"/> found for one row.</summary>
[JsonConverter(typeof(CheckStatusConverter))]
public enum CheckStatus
{
    /// <summary>Both bounds are the period's.</summary>
    Match,

    /// <summary>One or both bounds differ from the period's.</summary>
    Mismatch,

    /// <summary>The label or coordinates denote no period.</summary>
    Unknown,

    /// <summary>The label denotes more than one period.</summary>
    Ambiguous,
}

/// <summary>The result of <see cref="FiscalCalendar.Check"/> for one row.</summary>
/// <param name="Status">Whether the bounds match, or why they could not be compared.</param>
/// <param name="Period">The period the row names, with the expected bounds; null when unknown or ambiguous.</param>
/// <param name="Code">Why the row names no single period; null for a match or mismatch.</param>
/// <param name="Candidates">Every period an ambiguous label could denote; otherwise empty.</param>
public sealed record CheckRowResult(
    CheckStatus Status,
    Period? Period,
    ErrorCode? Code,
    IReadOnlyList<Candidate> Candidates);

/// <summary>The number of rows with each status.</summary>
public sealed record CheckCounts(int Match, int Mismatch, int Unknown, int Ambiguous);

/// <summary>One result per row, in the order of the rows, and the number of rows with each status.</summary>
public sealed record CheckResult(IReadOnlyList<CheckRowResult> Rows, CheckCounts Counts);

/// <summary>One fiscal year in which an <c>anchored</c> subdivision's rules conflict.</summary>
/// <param name="Start">The first day of the fiscal year.</param>
/// <param name="EndExclusive">The day after its last day.</param>
/// <param name="SubdivisionEndExclusive">Where the subdivision ends instead; null after 9999-12-31.</param>
public sealed record RuleConflict(DateOnly Start, DateOnly EndExclusive, DateOnly? SubdivisionEndExclusive);

/// <summary>What some error codes add. Exactly one property is set.</summary>
[JsonConverter(typeof(ErrorDetailsConverter))]
public sealed record ErrorDetails
{
    /// <summary>Every period the label could mean, for <see cref="ErrorCode.AmbiguousLabel"/>.</summary>
    public IReadOnlyList<Candidate>? Candidates { get; internal init; }

    /// <summary>
    /// The affected years, for <see cref="ErrorCode.YearNumberCollision"/> and <see cref="ErrorCode.MajorityTie"/>.
    /// </summary>
    public IReadOnlyList<int>? Years { get; internal init; }

    /// <summary>The affected years, for <see cref="ErrorCode.RuleConflict"/>.</summary>
    public IReadOnlyList<RuleConflict>? Conflicts { get; internal init; }
}

/// <summary>One error from the core.</summary>
/// <param name="Code">The stable code.</param>
/// <param name="Path">The JSON path of the offending field or argument; empty for the whole input.</param>
/// <param name="Message">What is wrong, in English. The wording may change in any release.</param>
/// <param name="Hint">How to fix it, where the core has a suggestion.</param>
/// <param name="Details">The candidates or years, for the codes that have them.</param>
public sealed record FiscalError(ErrorCode Code, string Path, string Message, string? Hint, ErrorDetails? Details);

/// <summary>The result of validating a definition: its identity, or its errors.</summary>
/// <param name="CalendarId">The first 16 hex digits of the SHA-256 of <c>Canonical</c>.</param>
/// <param name="Canonical">The canonical form of the definition, as JSON text.</param>
/// <param name="Errors">Every error, or null for a valid definition.</param>
public sealed record ValidationResult(
    string? CalendarId = null,
    string? Canonical = null,
    IReadOnlyList<FiscalError>? Errors = null)
{
    /// <summary>Whether the definition is valid.</summary>
    [MemberNotNullWhen(true, nameof(CalendarId), nameof(Canonical))]
    [MemberNotNullWhen(false, nameof(Errors))]
    public bool Ok => Errors is null;
}

/// <summary>
/// One day of a date dimension: the fixed columns that spec/api-v1.md describes, and the label columns that the
/// definition's naming schemes add.
/// </summary>
public sealed class DimensionRow
{
    public required DateOnly Date { get; init; }
    public required string CalendarId { get; init; }
    public required int FiscalYear { get; init; }
    public required int Quarter { get; init; }
    public required int Period { get; init; }
    public required int Week { get; init; }
    public required int DayOfYear { get; init; }
    public required int DayOfQuarter { get; init; }
    public required int DayOfPeriod { get; init; }
    public required int DayOfWeek { get; init; }
    public required DateOnly YearStart { get; init; }
    public required DateOnly YearLastDay { get; init; }
    public required DateOnly QuarterStart { get; init; }
    public required DateOnly QuarterLastDay { get; init; }
    public required DateOnly PeriodStart { get; init; }
    public required DateOnly PeriodLastDay { get; init; }
    public required DateOnly WeekStart { get; init; }
    public required DateOnly WeekLastDay { get; init; }
    public required bool YearHasExtraWeek { get; init; }
    public required bool PeriodHasExtraWeek { get; init; }
    public required bool WeekIsExtraWeek { get; init; }
    public required int PeriodOfQuarter { get; init; }
    public required int WeekOfQuarter { get; init; }
    public required int WeekOfPeriod { get; init; }
    public required int YearSeq { get; init; }
    public required int QuarterSeq { get; init; }
    public required int PeriodSeq { get; init; }
    public required int WeekSeq { get; init; }
    public required int DaysInYear { get; init; }
    public required int DaysInQuarter { get; init; }
    public required int DaysInPeriod { get; init; }
    public required int WeeksInYear { get; init; }

    /// <summary>
    /// The label columns by name, <c>label_&lt;scheme&gt;_&lt;level&gt;</c>. A label that cannot be formatted is null.
    /// </summary>
    [JsonIgnore]
    public IReadOnlyDictionary<string, string?> Labels => field ??= Extra
        .Where(column => column.Key.StartsWith("label_", StringComparison.Ordinal))
        .ToDictionary(column => column.Key, column => column.Value.GetString());

    [JsonInclude, JsonExtensionData]
    internal Dictionary<string, JsonElement> Extra { get; set; } = [];
}
