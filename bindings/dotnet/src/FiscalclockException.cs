// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
using System.Text.Json;

namespace Fiscalclock;

/// <summary>
/// One or more errors from the core. <see cref="Code"/>, <see cref="Path"/>, <see cref="Hint"/> and
/// <see cref="Details"/> describe the first; <see cref="Errors"/> holds every one.
/// </summary>
public sealed class FiscalclockException : Exception
{
    internal FiscalclockException(IReadOnlyList<FiscalError> errors)
        : base(Text(errors)) => Errors = errors;

    /// <summary>Every error the core reported, in its order. Never empty.</summary>
    public IReadOnlyList<FiscalError> Errors { get; }

    /// <summary>The first error's stable code.</summary>
    public ErrorCode Code => Errors[0].Code;

    /// <summary>The JSON path of the first error; empty for the whole input.</summary>
    public string Path => Errors[0].Path;

    /// <summary>How to fix the first error, where the core has a suggestion.</summary>
    public string? Hint => Errors[0].Hint;

    /// <summary>The first error's candidates or years, for the codes that have them.</summary>
    public ErrorDetails? Details => Errors[0].Details;

    internal static FiscalclockException FromJson(string json) =>
        new(JsonSerializer.Deserialize(json, ApiJson.Default.ValidationResult)!.Errors!);

    private static string Text(IReadOnlyList<FiscalError> errors)
    {
        FiscalError first = errors[0];
        string path = first.Path.Length == 0 ? "(whole input)" : first.Path;
        string hint = first.Hint is null ? "" : $" (hint: {first.Hint})";
        string more = errors.Count == 1 ? "" : $"; and {errors.Count - 1} more";
        return $"{ApiJson.CodeName(first.Code)} at {path}: {first.Message}{hint}{more}";
    }
}
