// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
using System.Runtime.InteropServices;
using System.Text;
using Microsoft.Win32.SafeHandles;

namespace Fiscalclock;

/// <summary>A native calendar. The runtime frees it once, after the last call that uses it.</summary>
internal sealed class CalendarHandle() : SafeHandleZeroOrMinusOneIsInvalid(ownsHandle: true)
{
    protected override bool ReleaseHandle()
    {
        Native.fiscalclock_calendar_free(handle);
        return true;
    }
}

/// <summary>The C ABI in crates/ffi/include/fiscalclock.h: strings in, the core's JSON out.</summary>
// DllImport, not LibraryImport: that generates unsafe C# code.
internal static class Native
{
    private const string Library = "fiscalclock_native";
    private const uint AbiMajor = 1;

    private static readonly UTF8Encoding StrictUtf8 = new(encoderShouldEmitUTF8Identifier: false, throwOnInvalidBytes: true);

    [DllImport(Library)]
    private static extern uint fiscalclock_abi_version();

    [DllImport(Library)]
    private static extern nint fiscalclock_version();

    [DllImport(Library)]
    private static extern nint fiscalclock_validate(byte[]? definition);

    [DllImport(Library)]
    private static extern CalendarHandle fiscalclock_calendar_new(byte[]? definition, out nint errors);

    [DllImport(Library)]
    private static extern nint fiscalclock_calendar_call(CalendarHandle calendar, byte[]? op, byte[]? args);

    [DllImport(Library)]
    private static extern nint fiscalclock_call(byte[]? definition, byte[]? op, byte[]? args);

    [DllImport(Library)]
    private static extern nint fiscalclock_infer(byte[]? args);

    [DllImport(Library)]
    internal static extern void fiscalclock_calendar_free(nint calendar);

    [DllImport(Library)]
    private static extern void fiscalclock_string_free(nint text);

    internal static string Version()
    {
        CheckAbi();
        return Marshal.PtrToStringUTF8(fiscalclock_version())!; // static, so not freed
    }

    internal static string Validate(string? definition)
    {
        CheckAbi();
        return Take(fiscalclock_validate(Utf8(definition)));
    }

    internal static string Call(string? definition, string? op, string? args)
    {
        CheckAbi();
        return Take(fiscalclock_call(Utf8(definition), Utf8(op), Utf8(args)));
    }

    internal static string Call(CalendarHandle calendar, string? op, string? args) =>
        Take(fiscalclock_calendar_call(calendar, Utf8(op), Utf8(args)));

    internal static string Infer(string? args)
    {
        CheckAbi();
        return Take(fiscalclock_infer(Utf8(args)));
    }

    internal static CalendarHandle NewCalendar(string? definition)
    {
        CheckAbi();
        CalendarHandle calendar = fiscalclock_calendar_new(Utf8(definition), out nint errors);
        if (errors == 0)
        {
            return calendar;
        }
        calendar.Dispose();
        throw FiscalclockException.FromJson(Take(errors));
    }

    private static void CheckAbi()
    {
        uint version = fiscalclock_abi_version();
        if (version >> 16 != AbiMajor)
        {
            throw new FiscalclockException([new FiscalError(
                ErrorCode.Internal,
                "",
                $"the native library has ABI version {version >> 16}.{version & 0xFFFF}, and this package needs {AbiMajor}.x",
                "use the native library that comes with this version of the Fiscalclock package",
                null)]);
        }
    }

    /// <summary>Copies a string the library returned, and frees it.</summary>
    private static string Take(nint text)
    {
        try
        {
            return Marshal.PtrToStringUTF8(text)!;
        }
        finally
        {
            fiscalclock_string_free(text);
        }
    }

    /// <summary>
    /// NUL-terminated UTF-8. The library itself reports what C cannot carry, so every error comes from the core:
    /// null becomes a NULL pointer, and a lone surrogate becomes invalid UTF-8.
    /// </summary>
    private static byte[]? Utf8(string? text)
    {
        if (text is null)
        {
            return null;
        }
        try
        {
            // A NUL would end the C string early and hide the rest. U+0001 is invalid in JSON wherever NUL is.
            return StrictUtf8.GetBytes(text.Replace('\0', '\u0001') + '\0');
        }
        catch (EncoderFallbackException)
        {
            return [0xFF, 0];
        }
    }
}
