// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! The C ABI of fiscalclock (ADR-0041), declared in `include/fiscalclock.h`.
//!
//! It passes JSON text between C and `fiscalclock::json` and nothing else.
//! cbindgen copies the comments on the exported functions into the header.

use std::ffi::{CStr, CString, c_char};
use std::panic::{AssertUnwindSafe, catch_unwind};
use std::ptr;

use fiscalclock::{Error, ErrorCode, FiscalCalendar, json};

/// ABI version 1.0, as `major << 16 | minor`.
const ABI_VERSION: u32 = 1 << 16;

/// A validated calendar. It never changes, so threads may share one.
pub struct FiscalclockCalendar(FiscalCalendar);

// Callers may share a handle across threads, so this must keep compiling.
const _: () = {
    const fn shareable<T: Send + Sync>() {}
    shareable::<FiscalclockCalendar>();
};

fn error_json(code: ErrorCode, message: String, hint: &str) -> String {
    json::errors_json(&[Error {
        code,
        path: String::new(),
        message,
        hint: Some(hint.into()),
        details: None,
    }])
}

/// Hands `s` to the caller, who frees it with `fiscalclock_string_free`.
fn into_c(s: String) -> *mut c_char {
    CString::new(s)
        .expect("the JSON writer escapes NUL")
        .into_raw()
}

/// Runs `f`, turning a panic into `INTERNAL` so that it never reaches C.
fn guard(f: impl FnOnce() -> String) -> *mut c_char {
    // `f` only reads immutable values, so a panic leaves nothing half-changed.
    catch_unwind(AssertUnwindSafe(|| into_c(f()))).unwrap_or_else(|_| {
        into_c(error_json(
            ErrorCode::Internal,
            "the library panicked".into(),
            "this is a bug in fiscalclock: report it with the definition, operation and arguments",
        ))
    })
}

/// Reads the string argument `name`, or returns the errors JSON.
///
/// # Safety
///
/// `s` is NULL or points to a NUL-terminated string that outlives `'a`.
unsafe fn text<'a>(s: *const c_char, name: &str) -> Result<&'a str, String> {
    if s.is_null() {
        return Err(null(name));
    }
    // SAFETY: `s` is not NULL, so the caller guarantees a NUL-terminated string.
    unsafe { CStr::from_ptr(s) }.to_str().map_err(|e| {
        error_json(
            ErrorCode::InvalidArgument,
            format!("{name} is not valid UTF-8: {e}"),
            "encode the string as UTF-8",
        )
    })
}

fn null(name: &str) -> String {
    error_json(
        ErrorCode::InvalidArgument,
        format!("{name} is a NULL pointer"),
        "pass a pointer to a value",
    )
}

/// The ABI version as `major << 16 | minor`. Version 1.0 is 0x00010000. A
/// program built for major version 1 works with every library whose major
/// version is 1.
#[unsafe(no_mangle)]
pub extern "C" fn fiscalclock_abi_version() -> u32 {
    ABI_VERSION
}

/// The library's version, such as "1.2.3". The string is static: do not free it.
#[unsafe(no_mangle)]
pub extern "C" fn fiscalclock_version() -> *const c_char {
    concat!(env!("CARGO_PKG_VERSION"), "\0").as_ptr().cast()
}

/// Validates a definition and returns the result, or the errors, as JSON. Free
/// the string with fiscalclock_string_free.
///
/// # Safety
///
/// `definition` is NULL or a NUL-terminated string.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn fiscalclock_validate(definition: *const c_char) -> *mut c_char {
    // SAFETY: the caller keeps this function's contract, which is `text`'s.
    guard(|| match unsafe { text(definition, "definition") } {
        Ok(definition) => json::validate(definition),
        Err(errors) => errors,
    })
}

/// Validates a definition and returns a calendar to make many calls with. Free
/// it with fiscalclock_calendar_free.
///
/// On failure it returns NULL and sets `*errors` to the errors as JSON, to be
/// freed with fiscalclock_string_free. On success it sets `*errors` to NULL.
/// `errors` may be NULL if the caller does not want them.
///
/// # Safety
///
/// `definition` is NULL or a NUL-terminated string. `errors` is NULL or points
/// to a writable `char *`, whose old value is overwritten and not freed.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn fiscalclock_calendar_new(
    definition: *const c_char,
    errors: *mut *mut c_char,
) -> *mut FiscalclockCalendar {
    let mut calendar = ptr::null_mut();
    let mut failure = ptr::null_mut();
    let built = catch_unwind(|| {
        // SAFETY: the caller keeps this function's contract, which is `text`'s.
        let definition = unsafe { text(definition, "definition") }?;
        FiscalCalendar::from_json(definition).map_err(|e| json::errors_json(e.as_slice()))
    });
    match built {
        Ok(Ok(built)) => calendar = Box::into_raw(Box::new(FiscalclockCalendar(built))),
        Ok(Err(json)) => failure = guard(|| json),
        Err(panic) => failure = guard(|| std::panic::resume_unwind(panic)),
    }
    if !errors.is_null() {
        // SAFETY: `errors` is not NULL, so the caller guarantees it is writable.
        unsafe { errors.write(failure) };
    } else if !failure.is_null() {
        // SAFETY: `failure` came from `guard` and nothing else holds it.
        unsafe { fiscalclock_string_free(failure) };
    }
    calendar
}

/// Runs operation `op` with the JSON object `args` on a calendar and returns
/// the result, or the errors, as JSON. Free the string with
/// fiscalclock_string_free.
///
/// # Safety
///
/// `calendar` is NULL or came from fiscalclock_calendar_new and is not freed
/// before this call returns. `op` and `args` are NULL or NUL-terminated strings.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn fiscalclock_calendar_call(
    calendar: *const FiscalclockCalendar,
    op: *const c_char,
    args: *const c_char,
) -> *mut c_char {
    guard(|| {
        // SAFETY: the caller guarantees that a calendar that is not NULL is live.
        let Some(calendar) = (unsafe { calendar.as_ref() }) else {
            return null("calendar");
        };
        // SAFETY: the caller keeps this function's contract, which is `text`'s.
        match unsafe { (text(op, "op"), text(args, "args")) } {
            (Ok(op), Ok(args)) => calendar.0.call_json(op, args),
            (Err(errors), _) | (_, Err(errors)) => errors,
        }
    })
}

/// Validates a definition, then runs operation `op` on it with the JSON object
/// `args`, and returns the result, or the errors, as JSON. Free the string
/// with fiscalclock_string_free. To make many calls with one definition, use
/// fiscalclock_calendar_new, which validates it once.
///
/// # Safety
///
/// Each argument is NULL or a NUL-terminated string.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn fiscalclock_call(
    definition: *const c_char,
    op: *const c_char,
    args: *const c_char,
) -> *mut c_char {
    guard(|| {
        // SAFETY: the caller keeps this function's contract, which is `text`'s.
        let inputs = unsafe {
            (
                text(definition, "definition"),
                text(op, "op"),
                text(args, "args"),
            )
        };
        match inputs {
            (Ok(definition), Ok(op), Ok(args)) => json::call(definition, op, args),
            (Err(errors), ..) | (_, Err(errors), _) | (.., Err(errors)) => errors,
        }
    })
}

/// Finds the definitions that fit the known period ends in the JSON object
/// `args`, and returns the candidates, or the errors, as JSON. Free the string
/// with fiscalclock_string_free.
///
/// # Safety
///
/// `args` is NULL or a NUL-terminated string.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn fiscalclock_infer(args: *const c_char) -> *mut c_char {
    // SAFETY: the caller keeps this function's contract, which is `text`'s.
    guard(|| match unsafe { text(args, "args") } {
        Ok(args) => json::infer(args),
        Err(errors) => errors,
    })
}

/// Frees a calendar. NULL is ignored.
///
/// # Safety
///
/// `calendar` is NULL or came from fiscalclock_calendar_new, is not freed
/// already, and no other thread is using it.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn fiscalclock_calendar_free(calendar: *mut FiscalclockCalendar) {
    if !calendar.is_null() {
        // SAFETY: the caller guarantees that this is the only use of a pointer
        // that `Box::into_raw` returned.
        let calendar = unsafe { Box::from_raw(calendar) };
        let _ = catch_unwind(AssertUnwindSafe(|| drop(calendar)));
    }
}

/// Frees a string that this library returned, except the one from
/// fiscalclock_version. NULL is ignored.
///
/// # Safety
///
/// `s` is NULL or came from this library, is unchanged, and is not freed already.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn fiscalclock_string_free(s: *mut c_char) {
    if !s.is_null() {
        // SAFETY: the caller guarantees that this is the only use of a pointer
        // that `CString::into_raw` returned.
        let s = unsafe { CString::from_raw(s) };
        let _ = catch_unwind(|| drop(s));
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const APRIL: &CStr = cr#"{"spec_version": 1,
        "year": {"type": "fixed_date", "start": {"month": 4, "day": 1}},
        "week": {"starts_on": "monday", "numbering": "contains_start"},
        "subdivision": {"type": "calendar_months", "month_start_day": 1, "quarters": [3,3,3,3]},
        "naming": {"default": "fy", "schemes": {"fy": {"year_number": "start",
                   "templates": {"year": "FY{yyyy}"}}}}}"#;
    const ARGS: &CStr = cr#"{"period": {"level": "year", "year": 2024}}"#;
    const LABEL: &str = r#"{"label":"FY2024","scheme":"fy"}"#;
    const NULL: *const c_char = ptr::null();
    const NOT_UTF8: *const c_char = c"\xff".as_ptr();

    /// Copies a returned string and frees it.
    fn take(s: *mut c_char) -> String {
        assert!(!s.is_null());
        // SAFETY: every caller passes a string this library has just returned.
        unsafe {
            let copy = CStr::from_ptr(s).to_str().unwrap().to_owned();
            fiscalclock_string_free(s);
            copy
        }
    }

    fn assert_error(s: *mut c_char, code: &str, message: &str) {
        let out = take(s);
        let start = format!(r#"{{"errors":[{{"code":"{code}","path":"","message":"{message}"#);
        assert!(out.starts_with(&start), "{out}");
    }

    #[test]
    fn versions() {
        assert_eq!(fiscalclock_abi_version(), 0x0001_0000);
        // SAFETY: the string is static and NUL-terminated.
        let version = unsafe { CStr::from_ptr(fiscalclock_version()) };
        assert_eq!(version.to_str(), Ok(env!("CARGO_PKG_VERSION")));
    }

    #[test]
    fn null_and_invalid_utf8_are_invalid_arguments() {
        let (april, op, args) = (APRIL.as_ptr(), c"format".as_ptr(), ARGS.as_ptr());
        let mut errors = ptr::null_mut();
        // SAFETY: every pointer is NULL, a C string literal, `errors`, or a
        // calendar that is freed last.
        unsafe {
            let calendar = fiscalclock_calendar_new(april, &mut errors);
            assert!(!calendar.is_null() && errors.is_null());
            for (bad, why) in [
                (NULL, "is a NULL pointer"),
                (NOT_UTF8, "is not valid UTF-8"),
            ] {
                let check = |s, name| assert_error(s, "INVALID_ARGUMENT", &format!("{name} {why}"));
                check(fiscalclock_validate(bad), "definition");
                check(fiscalclock_call(bad, op, args), "definition");
                check(fiscalclock_call(april, bad, args), "op");
                check(fiscalclock_call(april, op, bad), "args");
                check(fiscalclock_infer(bad), "args");
                check(fiscalclock_calendar_call(calendar, bad, args), "op");
                check(fiscalclock_calendar_call(calendar, op, bad), "args");
                assert!(fiscalclock_calendar_new(bad, &mut errors).is_null());
                check(errors, "definition");
                assert!(fiscalclock_calendar_new(bad, ptr::null_mut()).is_null());
            }
            assert_error(
                fiscalclock_calendar_call(ptr::null(), op, args),
                "INVALID_ARGUMENT",
                "calendar is a NULL pointer",
            );
            fiscalclock_calendar_free(calendar);
            fiscalclock_calendar_free(ptr::null_mut());
            fiscalclock_string_free(ptr::null_mut());
        }
    }

    #[test]
    fn a_panic_becomes_internal() {
        assert_error(guard(|| panic!("on purpose")), "INTERNAL", "the library");
    }

    #[test]
    fn threads_share_a_calendar() {
        // SAFETY: the definition is a C string literal, and `errors` may be NULL.
        let calendar = unsafe { fiscalclock_calendar_new(APRIL.as_ptr(), ptr::null_mut()) };
        // SAFETY: the calendar is live until every thread has finished.
        let shared = unsafe { calendar.as_ref() }.unwrap();
        std::thread::scope(|scope| {
            for _ in 0..8 {
                scope.spawn(|| {
                    for _ in 0..100 {
                        // SAFETY: the calendar is live and the strings are literals.
                        let out = unsafe {
                            fiscalclock_calendar_call(shared, c"format".as_ptr(), ARGS.as_ptr())
                        };
                        assert_eq!(take(out), LABEL);
                    }
                });
            }
        });
        // SAFETY: no thread uses the calendar any more, and it is freed once.
        unsafe { fiscalclock_calendar_free(calendar) };
    }
}
