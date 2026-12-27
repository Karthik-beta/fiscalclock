// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
using System.Text.Json;
using System.Text.Json.Nodes;
using System.Text.Json.Serialization.Metadata;

namespace Fiscalclock;

/// <summary>
/// A calendar built from a validated definition. Every computation happens in the Rust core; this class only converts
/// values to and from its JSON. A calendar never changes, so threads may share one. The operations are specified in
/// https://github.com/Karthik-beta/fiscalclock/blob/main/spec/api-v1.md.
/// </summary>
public sealed class FiscalCalendar
{
    // Not IDisposable: the handle's finalizer frees the calendar, so no call can meet a disposed one.
    private readonly CalendarHandle handle;

    /// <summary>Validates a definition, given as JSON text.</summary>
    /// <exception cref="FiscalclockException">The definition is invalid.</exception>
    public FiscalCalendar(string definition) => handle = Native.NewCalendar(definition);

    /// <summary>The version of the native library.</summary>
    public static string CoreVersion => Native.Version();

    /// <summary>The first 16 hex digits of the SHA-256 of the canonical form. Computed on each read.</summary>
    public string CalendarId => Identity().CalendarId!;

    /// <summary>The canonical form of the definition, as JSON text. Computed on each read.</summary>
    public string CanonicalJson => Identity().Canonical!;

    /// <summary>Validates a definition. Does not throw for an invalid one.</summary>
    public static ValidationResult Validate(string definition) =>
        JsonSerializer.Deserialize(ValidateJson(definition), ApiJson.Default.ValidationResult)!;

    /// <summary>Validates a definition and returns the core's JSON unchanged.</summary>
    public static string ValidateJson(string definition) => Native.Validate(definition);

    /// <summary>
    /// The definitions that fit the known last days of fiscal years and quarters. The <c>Undetermined</c> fields of a
    /// candidate are placeholders that the dates cannot decide, so decide them before use.
    /// </summary>
    public static InferResult Infer(IEnumerable<DateLike> yearEnds, IEnumerable<DateLike>? quarterEnds = null) =>
        Read(
            InferJson(new JsonObject { ["year_ends"] = Dates(yearEnds), ["quarter_ends"] = Dates(quarterEnds) }.ToJsonString()),
            ApiJson.Default.InferResult);

    /// <summary>Runs <c>infer</c> on JSON arguments and returns the core's JSON unchanged.</summary>
    public static string InferJson(string args) => Native.Infer(args);

    /// <summary>
    /// Runs one operation on a definition and returns the core's JSON unchanged. An error is JSON too, not an exception.
    /// </summary>
    public static string CallJson(string definition, string op, string args) => Native.Call(definition, op, args);

    /// <summary>
    /// Runs one operation on this calendar and returns the core's JSON unchanged. An error is JSON too, not an exception.
    /// </summary>
    public string CallJson(string op, string args) => Native.Call(handle, op, args);

    /// <summary>The year, quarter, period and week containing <paramref name="date"/>.</summary>
    public Location Locate(DateLike date) =>
        Call("locate", new() { ["date"] = date.Text }, ApiJson.Default.Location);

    /// <summary>The period with these coordinates. A year has no <paramref name="index"/>.</summary>
    public Period Period(Level level, int year, int? index = null) =>
        Call("period", new() { ["level"] = Name(level), ["year"] = year, ["index"] = index }, ApiJson.Default.Period);

    /// <summary>The period <paramref name="n"/> steps away at the same level.</summary>
    public Period Shift(PeriodRef period, long n) =>
        Call("shift", new() { ["period"] = Coordinates(period), ["n"] = n }, ApiJson.Default.Period);

    /// <summary>The enclosing period one level up.</summary>
    public Period Parent(PeriodRef period) =>
        Call("parent", new() { ["period"] = Coordinates(period) }, ApiJson.Default.Period);

    /// <summary>The periods at <paramref name="level"/> inside <paramref name="period"/>, in order.</summary>
    public IReadOnlyList<Period> Children(PeriodRef period, Level level) =>
        Call("children", new() { ["period"] = Coordinates(period), ["level"] = Name(level) }, ApiJson.Default.PeriodArray);

    /// <summary>The fiscal years numbered <paramref name="first"/> to <paramref name="last"/>, inclusive.</summary>
    public IReadOnlyList<Period> Years(int first, int last) =>
        Call("years", new() { ["from"] = first, ["to"] = last }, ApiJson.Default.PeriodArray);

    /// <summary>The label of a period under <paramref name="scheme"/>, or under the default scheme.</summary>
    public string Format(PeriodRef period, string? scheme = null)
    {
        JsonObject args = new() { ["period"] = Coordinates(period) };
        if (scheme is not null)
        {
            args["scheme"] = scheme;
        }
        return Call("format", args, ApiJson.Default.FormatResult).Label;
    }

    /// <summary>The period a label names.</summary>
    /// <exception cref="FiscalclockException">
    /// <see cref="ErrorCode.AmbiguousLabel"/> when several periods match, with each in <c>Details.Candidates</c>.
    /// </exception>
    public Period Parse(string label) => Call("parse", new() { ["label"] = label }, ApiJson.Default.Period);

    /// <summary>One row per day from <paramref name="start"/> up to, but not including, <paramref name="endExclusive"/>.</summary>
    public IReadOnlyList<DimensionRow> Dimension(DateLike start, DateLike endExclusive) =>
        Call("dimension", Range(start, endExclusive), ApiJson.Default.DimensionRowArray);

    /// <summary>The rows of <see cref="Dimension"/> as RFC 4180 CSV text.</summary>
    public string DimensionCsv(DateLike start, DateLike endExclusive) =>
        Call("dimension_csv", Range(start, endExclusive), ApiJson.Default.String);

    /// <summary>The periods at <paramref name="level"/> that share a day with the range, in order.</summary>
    public IReadOnlyList<Period> Overlapping(Level level, DateLike start, DateLike endExclusive)
    {
        JsonObject args = Range(start, endExclusive);
        args["level"] = Name(level);
        return Call("overlapping", args, ApiJson.Default.PeriodArray);
    }

    /// <summary>The period at <paramref name="level"/> containing a date, and its days up to and including that date.</summary>
    public ToDate ToDate(Level level, DateLike date) =>
        Call("to_date", new() { ["level"] = Name(level), ["date"] = date.Text }, ApiJson.Default.ToDate);

    /// <summary>The <paramref name="n"/> periods ending with the one that contains a date, oldest first.</summary>
    public IReadOnlyList<Period> Trailing(Level level, DateLike date, int n) =>
        Call("trailing", new() { ["level"] = Name(level), ["date"] = date.Text, ["n"] = n }, ApiJson.Default.PeriodArray);

    /// <summary>
    /// Compares the start and end of each row with the period the row names. <paramref name="ends"/> says which day a row's
    /// end is, and has no default. A label that denotes no period, or several, is a result and does not throw.
    /// </summary>
    public CheckResult Check(IEnumerable<CheckRow> rows, CheckEnds ends) =>
        Call("check", new() { ["ends"] = Name(ends), ["rows"] = Rows(rows) }, ApiJson.Default.CheckResult);

    /// <summary>The rules applied to locate a date, step by step.</summary>
    public Explanation Explain(DateLike date) =>
        Call("explain", new() { ["date"] = date.Text }, ApiJson.Default.Explanation);

    /// <summary>The whole definition as one paragraph of English, for a person to confirm.</summary>
    public Description Describe() => Call("describe", new(), ApiJson.Default.Description);

    private ValidationResult Identity() => Call("validate", new(), ApiJson.Default.ValidationResult);

    private T Call<T>(string op, JsonObject args, JsonTypeInfo<T> type) => Read(CallJson(op, args.ToJsonString()), type);

    // spec/api-v1.md fixes the key order and allows no whitespace, so this prefix marks every error and nothing else.
    private static T Read<T>(string json, JsonTypeInfo<T> type) =>
        json.StartsWith("{\"errors\":", StringComparison.Ordinal)
            ? throw FiscalclockException.FromJson(json)
            : JsonSerializer.Deserialize(json, type)!;

    // A value outside the enum becomes its number, which the core rejects at the argument's path.
    private static string Name(Enum value) => value.ToString().ToLowerInvariant();

    private static JsonObject? Coordinates(PeriodRef? period) => period is null
        ? null
        : new JsonObject { ["level"] = Name(period.Level), ["year"] = period.Year, ["index"] = period.Index };

    private static JsonObject Range(DateLike start, DateLike endExclusive) =>
        new() { ["start"] = start.Text, ["end_exclusive"] = endExclusive.Text };

    private static JsonArray? Dates(IEnumerable<DateLike>? dates) =>
        dates is null ? null : new JsonArray([.. dates.Select(date => (JsonNode?)date.Text)]);

    // A null row stays null, and the core reports it at its place in "rows".
    private static JsonArray? Rows(IEnumerable<CheckRow>? rows) =>
        rows is null ? null : new JsonArray([.. rows.Select(row => (JsonNode?)Row(row))]);

    private static JsonObject? Row(CheckRow? row)
    {
        if (row is null)
        {
            return null;
        }
        JsonObject args = Coordinates(row.Period) ?? new();
        args["label"] = row.Label;
        args["start"] = row.Start.Text;
        args["end"] = row.End.Text;
        return args;
    }
}
