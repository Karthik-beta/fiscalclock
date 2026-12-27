// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
// The test suite of the .NET package: a plain program, so it needs no third-party packages. It runs every test,
// prints one line each, and exits with 1 if any failed. The conformance replay writes target/transcripts/dotnet.txt,
// which CI compares byte for byte with the transcripts of the other languages.
using System.Globalization;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Text;
using System.Text.Json;
using Fiscalclock;

// The structure of the NRF 4-5-4 calendar, as in the Python and JavaScript suites.
const string Definition = """
    {"spec_version": 1,
     "year": {"type": "week_based", "anchor": {"edge": "end", "month": 1, "day": "last", "rule": "nearest"}},
     "week": {"starts_on": "sunday", "numbering": "contains_start"},
     "subdivision": {"type": "week_pattern", "periods": [4, 5, 4, 4, 5, 4, 4, 5, 4, 4, 5, 4],
                     "quarters": [3, 3, 3, 3], "extra_week": {"period": 12}},
     "naming": {"default": "fy", "schemes": {"fy": {"year_number": "start",
                "templates": {"year": "FY{yyyy}", "quarter": "Q{q} FY{yyyy}"}}}}}
    """;

string root = AppContext.BaseDirectory;
while (!File.Exists(Path.Combine(root, "conformance", "cases.jsonl")))
{
    root = Path.GetDirectoryName(root) ?? throw new FileNotFoundException("no conformance/cases.jsonl above the program");
}

// Writes a typed result back in the core's form.
JsonSerializerOptions coreForm = new() { PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower };

FiscalCalendar cal = new(Definition);

(string Name, Action Run)[] tests =
[
    ("periods have native dates", () =>
    {
        Period fy = cal.Period(Level.Year, 2023);
        Equal(new DateOnly(2023, 1, 29), fy.Start);
        Equal(new DateOnly(2024, 2, 4), fy.EndExclusive);
        Equal(new DateOnly(2024, 2, 3), fy.LastDay);
        Equal((371, (int?)53, true), (fy.Days, fy.Weeks, fy.HasExtraWeek));
    }),
    ("locate, format and parse", () =>
    {
        Location here = cal.Locate(new DateOnly(2024, 2, 3));
        Equal("Q4 FY2023", cal.Format(here.Quarter));
        Equal("Q4 FY2023", cal.Format(here.Quarter, "fy"));
        Equal(here.Quarter, cal.Parse("Q4 FY2023"));
        Equal(here, cal.Locate("2024-02-03"));
    }),
    ("navigation takes a period or its coordinates", () =>
    {
        Period q4 = cal.Period(Level.Quarter, 2023, 4);
        PeriodRef coordinates = new(Level.Quarter, 2023, 4);
        Equal(cal.Period(Level.Quarter, 2024, 1), cal.Shift(q4, 1));
        Equal(cal.Shift(q4, 1), cal.Shift(coordinates, 1));
        Equal(cal.Period(Level.Year, 2023), cal.Parent(q4));
        Equal(3, cal.Children(q4, Level.Period).Count);
        Equal("2022 2023 2024", string.Join(' ', cal.Years(2022, 2024).Select(year => year.Year)));
    }),
    ("range operations", () =>
    {
        IReadOnlyList<Period> weeks = cal.Overlapping(Level.Week, "2024-02-03", new DateOnly(2024, 2, 5));
        Equal("2023/53 2024/1", string.Join(' ', weeks.Select(week => $"{week.Year}/{week.Index}")));
        ToDate quarter = cal.ToDate(Level.Quarter, new DateOnly(2024, 2, 3));
        Equal((new DateOnly(2023, 10, 29), new DateOnly(2024, 2, 4), 98), (quarter.Start, quarter.EndExclusive, quarter.Days));
        IReadOnlyList<Period> quarters = cal.Trailing(Level.Quarter, "2024-02-04", 2);
        Equal("2023/4 2024/1", string.Join(' ', quarters.Select(q => $"{q.Year}/{q.Index}")));
    }),
    ("check", () =>
    {
        DateOnly start = new(2023, 1, 29);
        CheckRow good = new("FY2023", start, "2024-02-03");
        CheckRow[] rows = [good, new(cal.Period(Level.Quarter, 2023, 4), "2023-10-29", "2024-02-02"), new("nope", start, "2024-02-03")];
        CheckResult result = cal.Check(rows, CheckEnds.Inclusive);
        Equal("Match Mismatch Unknown", string.Join(' ', result.Rows.Select(row => row.Status)));
        Equal(new DateOnly(2024, 2, 3), result.Rows[1].Period!.LastDay);
        Equal(ErrorCode.LabelNotRecognised, result.Rows[2].Code!.Value);
        Equal(new CheckCounts(1, 1, 1, 0), result.Counts);
        Equal(1, cal.Check([good], CheckEnds.Exclusive).Counts.Mismatch);
        Throws(ErrorCode.InvalidArgument, "ends", () => cal.Check([good], (CheckEnds)9));
        Throws(ErrorCode.InvalidArgument, "rows", () => cal.Check(null!, CheckEnds.Inclusive));
        Throws(ErrorCode.InvalidArgument, "rows[1]", () => cal.Check([good, null!], CheckEnds.Inclusive));
        Throws(ErrorCode.InvalidDate, "rows[1].end", () => cal.Check([good, new("FY2023", start, "2024-02-30")], CheckEnds.Inclusive));
        Throws(ErrorCode.InvalidArgument, "rows[0].end", () => cal.Check([new("FY2023", start, default)], CheckEnds.Inclusive));
    }),
    ("dimension", () =>
    {
        IReadOnlyList<DimensionRow> rows = cal.Dimension(new DateOnly(2024, 2, 3), "2024-02-05");
        Equal("2023 2024", string.Join(' ', rows.Select(row => row.FiscalYear)));
        Equal("Q4 FY2023", rows[0].Labels["label_fy_quarter"]);
        Equal(3, cal.DimensionCsv("2024-02-03", "2024-02-05").Split('\n', StringSplitOptions.RemoveEmptyEntries).Length);
    }),
    ("infer", () =>
    {
        InferResult result = FiscalCalendar.Infer([new DateOnly(2023, 1, 28), "2024-02-03"]);
        Equal(1, result.Candidates.Count);
        Equal("naming subdivision", string.Join(' ', result.Candidates[0].Undetermined));
        Equal(new DateOnly(2024, 2, 3), new FiscalCalendar(result.Candidates[0].Definition).Period(Level.Year, 2024).LastDay);
        Throws(ErrorCode.InvalidArgument, "year_ends", () => FiscalCalendar.Infer([]));
        Throws(ErrorCode.InvalidArgument, "year_ends", () => FiscalCalendar.Infer(null!));
        Throws(ErrorCode.InvalidDate, "quarter_ends[0]", () => FiscalCalendar.Infer(["2023-01-28"], ["2023-02-30"]));
    }),
    ("typed results hold everything in the core's JSON", () =>
    {
        const string Q4 = """{"period":{"level":"quarter","year":2023,"index":4}}""";
        const string Days = """{"start":"2024-02-03","end_exclusive":"2024-02-05"}""";
        const string Date = """{"date":"2024-02-03"}""";
        Same(cal.CallJson("locate", Date), cal.Locate("2024-02-03"));
        Same(cal.CallJson("parent", Q4), cal.Parent(new(Level.Quarter, 2023, 4)));
        Same(cal.CallJson("to_date", """{"level":"week","date":"2024-02-03"}"""), cal.ToDate(Level.Week, "2024-02-03"));
        Same(cal.CallJson("dimension", Days), cal.Dimension("2024-02-03", "2024-02-05"));
        Same(
            cal.CallJson("check", """{"ends":"exclusive","rows":[{"label":"FY2023","start":"2023-01-29","end":"2024-02-04"},{"level":"year","year":20230,"start":"2023-01-29","end":"2024-02-04"}]}"""),
            cal.Check([new("FY2023", "2023-01-29", "2024-02-04"), new(new PeriodRef(Level.Year, 20230), "2023-01-29", "2024-02-04")], CheckEnds.Exclusive));
        Same(cal.CallJson("explain", Date), cal.Explain("2024-02-03"));
        Same(cal.CallJson("describe", "{}"), cal.Describe());
        Same(FiscalCalendar.InferJson("""{"year_ends":["2023-01-28"]}"""), FiscalCalendar.Infer(["2023-01-28"]));
    }),
    ("the *Json methods return the core's JSON", () =>
    {
        const string Args = """{"period":{"level":"quarter","year":2023,"index":4}}""";
        const string Expected = """{"label":"Q4 FY2023","scheme":"fy"}""";
        Equal(Expected, cal.CallJson("format", Args));
        Equal(Expected, FiscalCalendar.CallJson(Definition, "format", Args));
    }),
    ("validate", () =>
    {
        ValidationResult valid = FiscalCalendar.Validate(Definition);
        Equal((true, cal.CalendarId, cal.CanonicalJson), (valid.Ok, valid.CalendarId!, valid.Canonical!));
        Equal(cal.CalendarId, new FiscalCalendar(cal.CanonicalJson).CalendarId);

        string shortYear = Definition.Replace("[4, 5, 4, 4, 5, 4, 4, 5, 4, 4, 5, 4]", "[4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4]");
        Equal(false, FiscalCalendar.Validate(shortYear).Ok);
        Throws(ErrorCode.WeeksSumMismatch, "subdivision.periods", () => new FiscalCalendar(shortYear));
    }),
    ("an ambiguous label gives every candidate", () =>
    {
        FiscalCalendar twoSchemes = new(Definition.Replace(
            "\"schemes\": {", "\"schemes\": {\"by_end\": {\"year_number\": \"end\", \"templates\": {\"year\": \"FY{yyyy}\"}}, "));
        FiscalclockException error = Throws(ErrorCode.AmbiguousLabel, "label", () => twoSchemes.Parse("FY2024"));
        Equal("by_end fy", string.Join(' ', error.Details!.Candidates!.Select(candidate => candidate.Scheme).Order()));
        CheckRowResult row = twoSchemes.Check([new("FY2024", "2024-02-04", "2025-02-01")], CheckEnds.Inclusive).Rows[0];
        Equal((CheckStatus.Ambiguous, 2), (row.Status, row.Candidates.Count));
        Equal(true, error.Message.StartsWith("AMBIGUOUS_LABEL at label: ", StringComparison.Ordinal));
    }),
    ("wrong arguments are errors from the core", () =>
    {
        Throws(ErrorCode.InvalidDate, "date", () => cal.Locate("2024-02-03T00:00:00"));
        Throws(ErrorCode.InvalidArgument, "date", () => cal.Locate(default));
        Throws(ErrorCode.InvalidArgument, "period", () => cal.Parent((Period)null!));
        Throws(ErrorCode.InvalidArgument, "level", () => cal.Period((Level)9, 2023, 1));
        Throws(ErrorCode.InvalidArgument, "index", () => cal.Period(Level.Year, 2023, 1));
        Throws(ErrorCode.SchemeNotFound, "scheme", () => cal.Format(new(Level.Year, 2023), "none"));
    }),
    ("text that C cannot carry is an error, not cut short or changed", () =>
    {
        Throws(ErrorCode.InvalidArgument, "", () => new FiscalCalendar(null!));
        Throws(ErrorCode.InvalidJson, "", () => new FiscalCalendar(Definition + "\0"));
        Throws(ErrorCode.InvalidArgument, "", () => new FiscalCalendar(Definition + "\uD800"));
        Equal(true, cal.CallJson("describe\0", "{}").StartsWith("""{"errors":[{"code":"INVALID_ARGUMENT","path":"op",""", StringComparison.Ordinal));
    }),
    // AGENTS.md design rule 4: a type with a time of day must not become a date.
    ("only DateOnly and strings convert to a date", () =>
    {
        IEnumerable<string> sources = typeof(DateLike).GetMethods(BindingFlags.Public | BindingFlags.Static)
            .Where(method => method.Name is "op_Implicit" or "op_Explicit")
            .Select(method => method.GetParameters()[0].ParameterType.Name);
        Equal("DateOnly String", string.Join(' ', sources.Order(StringComparer.Ordinal)));
        Equal(0, typeof(DateLike).GetConstructors().Length);
    }),
    ("the current culture changes nothing", () =>
    {
        CultureInfo before = CultureInfo.CurrentCulture;
        try
        {
            // Thai dates count Buddhist-era years, and Turkish lowers I to a dotless i.
            foreach (string culture in (string[])["th-TH", "tr-TR"])
            {
                CultureInfo.CurrentCulture = CultureInfo.GetCultureInfo(culture);
                Equal(new DateOnly(2024, 2, 3), cal.Locate(new DateOnly(2024, 2, 3)).Date);
                Equal(2023, cal.Period(Level.Period, 2023, 1).Year);
            }
        }
        finally
        {
            CultureInfo.CurrentCulture = before;
        }
    }),
    ("threads share a calendar", () =>
        Parallel.For(0, 8, _ =>
        {
            for (int i = 0; i < 100; i++)
            {
                Equal("FY2023", cal.Format(new(Level.Year, 2023)));
            }
        })),
    ("dropped calendars are freed", () =>
    {
        for (int i = 0; i < 1000; i++)
        {
            _ = new FiscalCalendar(Definition);
        }
        GC.Collect();
        GC.WaitForPendingFinalizers();
        Equal("FY2023", cal.Format(new(Level.Year, 2023)));
    }),
    ("every conformance case", Replay),
];

int failed = 0;
foreach ((string name, Action run) in tests)
{
    try
    {
        run();
        Console.WriteLine($"ok: {name}");
    }
    catch (Exception error)
    {
        failed++;
        Console.WriteLine($"FAIL: {name}\n{error}");
    }
}
Console.WriteLine($"{tests.Length - failed} of {tests.Length} tests passed with fiscalclock {FiscalCalendar.CoreVersion}");
return failed == 0 ? 0 : 1;

void Replay()
{
    string transcript = Path.Combine(root, "target", "transcripts", "dotnet.txt");
    Directory.CreateDirectory(Path.GetDirectoryName(transcript)!);
    int count = 0;
    using (StreamWriter writer = new(transcript, append: false, new UTF8Encoding(encoderShouldEmitUTF8Identifier: false)))
    {
        foreach (string line in File.ReadLines(Path.Combine(root, "conformance", "cases.jsonl")))
        {
            using JsonDocument record = JsonDocument.Parse(line);
            string Field(string name) => record.RootElement.GetProperty(name).GetString()!;
            (string id, string definition, string op, string args) = (Field("id"), Field("definition"), Field("op"), Field("args"));
            string result = op switch
            {
                "validate" => FiscalCalendar.ValidateJson(definition),
                "infer" => FiscalCalendar.InferJson(args),
                _ => FiscalCalendar.CallJson(definition, op, args),
            };
            writer.Write($"{id}\t{result}\n");
            count++;
            if (op == "infer")
            {
                continue; // takes no calendar
            }
            try
            {
                Equal(result, new FiscalCalendar(definition).CallJson(op, args), id);
            }
            catch (FiscalclockException error)
            {
                SameErrors(result, error.Errors, id);
            }
        }
    }
    Equal(true, count > 0);
    Console.WriteLine($"{count} cases in {transcript}");
}

// The typed errors of an invalid definition hold everything in the core's JSON.
void SameErrors(string json, IReadOnlyList<FiscalError> errors, string id)
{
    using JsonDocument document = JsonDocument.Parse(json);
    JsonElement raw = document.RootElement.GetProperty("errors");
    Equal(raw.GetArrayLength(), errors.Count, id);
    for (int i = 0; i < errors.Count; i++)
    {
        FiscalError error = errors[i];
        object? details = error.Details switch
        {
            null => null,
            { Candidates: { } candidates } => new { candidates },
            { Years: { } years } => new { years },
            { Conflicts: { } conflicts } => new { years = conflicts },
            _ => "no property is set",
        };
        Same(raw[i].GetRawText(), new { error.Code, error.Path, error.Message, error.Hint, details }, id);
    }
}

// Compares values, not text: this serialiser escapes some characters that the core writes as they are.
void Same<T>(string json, T typed, [CallerArgumentExpression(nameof(typed))] string what = "")
{
    string back = JsonSerializer.Serialize(typed, coreForm);
    using JsonDocument want = JsonDocument.Parse(json);
    using JsonDocument got = JsonDocument.Parse(back);
    if (!JsonElement.DeepEquals(want.RootElement, got.RootElement))
    {
        throw new InvalidOperationException($"{what}: expected {json}, got {back}");
    }
}

static void Equal<T>(T want, T got, [CallerArgumentExpression(nameof(got))] string what = "")
{
    if (!EqualityComparer<T>.Default.Equals(want, got))
    {
        throw new InvalidOperationException($"{what}: expected {want}, got {got}");
    }
}

static FiscalclockException Throws(ErrorCode code, string path, Action action)
{
    try
    {
        action();
    }
    catch (FiscalclockException error)
    {
        Equal((code, path), (error.Code, error.Path));
        return error;
    }
    throw new InvalidOperationException($"expected {code} at \"{path}\", but nothing was thrown");
}
