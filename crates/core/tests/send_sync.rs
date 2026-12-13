// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! Every type re-exported from the crate root is `Send` and `Sync`, so a
//! binding can share one calendar between threads, as the free-threaded
//! Python wheel does (#117). A field that is not, such as an `Rc` or a `Cell`,
//! stops this file compiling.

use fiscalclock::{
    Candidate, Date, Definition, Details, DimensionRow, Error, ErrorCode, Errors, Explanation,
    FiscalCalendar, Level, Location, ParseDateError, Period, RuleConflict, Step, Weekday,
};

fn assert_send_sync<T: Send + Sync>() {}

#[test]
fn public_types_are_send_and_sync() {
    assert_send_sync::<FiscalCalendar>();
    assert_send_sync::<Level>();
    assert_send_sync::<Location>();
    assert_send_sync::<Period>();
    assert_send_sync::<Date>();
    assert_send_sync::<ParseDateError>();
    assert_send_sync::<Weekday>();
    assert_send_sync::<Definition>();
    assert_send_sync::<DimensionRow>();
    assert_send_sync::<Candidate>();
    assert_send_sync::<Details>();
    assert_send_sync::<Error>();
    assert_send_sync::<ErrorCode>();
    assert_send_sync::<Errors>();
    assert_send_sync::<RuleConflict>();
    assert_send_sync::<Explanation>();
    assert_send_sync::<Step>();
}
