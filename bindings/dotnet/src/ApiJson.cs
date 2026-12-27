// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
using System.Text.Json;
using System.Text.Json.Serialization;

namespace Fiscalclock;

/// <summary>How the core's JSON, spec/api-v1.md, maps to the types in Types.cs.</summary>
[JsonSourceGenerationOptions(
    PropertyNamingPolicy = JsonKnownNamingPolicy.SnakeCaseLower,
    RespectRequiredConstructorParameters = true)]
[JsonSerializable(typeof(ValidationResult))]
[JsonSerializable(typeof(Period[]))]
[JsonSerializable(typeof(Location))]
[JsonSerializable(typeof(ToDate))]
[JsonSerializable(typeof(FormatResult))]
[JsonSerializable(typeof(DimensionRow[]))]
[JsonSerializable(typeof(CheckResult))]
[JsonSerializable(typeof(Explanation))]
[JsonSerializable(typeof(Description))]
[JsonSerializable(typeof(InferResult))]
[JsonSerializable(typeof(Candidate[]))]
[JsonSerializable(typeof(RuleConflict[]))]
[JsonSerializable(typeof(int[]))]
[JsonSerializable(typeof(string))]
internal sealed partial class ApiJson : JsonSerializerContext
{
    /// <summary>The code as the core writes it, such as <c>INVALID_DATE</c>.</summary>
    internal static string CodeName(ErrorCode code) => JsonNamingPolicy.SnakeCaseUpper.ConvertName(code.ToString());
}

internal sealed record FormatResult(string Label, string Scheme);

internal sealed class LevelConverter() : JsonStringEnumConverter<Level>(JsonNamingPolicy.SnakeCaseLower);

internal sealed class CheckStatusConverter() : JsonStringEnumConverter<CheckStatus>(JsonNamingPolicy.SnakeCaseLower);

internal sealed class ErrorCodeConverter() : JsonStringEnumConverter<ErrorCode>(JsonNamingPolicy.SnakeCaseUpper);

/// <summary>Keeps a nested object as the core's own text.</summary>
internal sealed class RawJsonConverter : JsonConverter<string>
{
    public override string Read(ref Utf8JsonReader reader, Type typeToConvert, JsonSerializerOptions options)
    {
        using JsonDocument document = JsonDocument.ParseValue(ref reader);
        return document.RootElement.GetRawText();
    }

    public override void Write(Utf8JsonWriter writer, string value, JsonSerializerOptions options) =>
        writer.WriteRawValue(value);
}

/// <summary>Reads <c>details</c>, whose <c>years</c> are numbers for some codes and objects for another.</summary>
internal sealed class ErrorDetailsConverter : JsonConverter<ErrorDetails>
{
    public override ErrorDetails Read(ref Utf8JsonReader reader, Type typeToConvert, JsonSerializerOptions options)
    {
        using JsonDocument document = JsonDocument.ParseValue(ref reader);
        JsonElement details = document.RootElement;
        if (details.TryGetProperty("candidates", out JsonElement candidates))
        {
            return new ErrorDetails { Candidates = candidates.Deserialize(ApiJson.Default.CandidateArray) };
        }
        JsonElement years = details.GetProperty("years");
        return years.GetArrayLength() > 0 && years[0].ValueKind == JsonValueKind.Object
            ? new ErrorDetails { Conflicts = years.Deserialize(ApiJson.Default.RuleConflictArray) }
            : new ErrorDetails { Years = years.Deserialize(ApiJson.Default.Int32Array) };
    }

    public override void Write(Utf8JsonWriter writer, ErrorDetails value, JsonSerializerOptions options) =>
        throw new NotSupportedException("the core writes error details; use the *Json methods for its text");
}
