// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! The bulk path of `FiscalCalendar.locate_arrow` (ADR-0057): the part of the
//! Arrow C data and stream interfaces that reads one date32 column and exports
//! one table, passed in PyCapsules.
//!
//! It only converts. Every value in the result is a field of the
//! `fiscalclock::Location` that the core returns for that date.
//!
//! This is the one module of the binding with `unsafe` code. The struct
//! layouts and the ownership rules are those of
//! <https://arrow.apache.org/docs/format/CDataInterface.html> and
//! <https://arrow.apache.org/docs/format/CStreamInterface.html>.

use std::ffi::{CStr, c_char, c_int, c_void};
use std::sync::Arc;
use std::{ptr, slice};

use fiscalclock::{Date, Error, ErrorCode, FiscalCalendar, Location, json};
use pyo3::prelude::*;
use pyo3::types::PyCapsule;

#[repr(C)]
struct ArrowSchema {
    format: *const c_char,
    name: *const c_char,
    metadata: *const c_char,
    flags: i64,
    n_children: i64,
    children: *mut *mut ArrowSchema,
    dictionary: *mut ArrowSchema,
    release: Option<unsafe extern "C" fn(*mut ArrowSchema)>,
    private_data: *mut c_void,
}

#[repr(C)]
struct ArrowArray {
    length: i64,
    null_count: i64,
    offset: i64,
    n_buffers: i64,
    n_children: i64,
    buffers: *mut *const c_void,
    children: *mut *mut ArrowArray,
    dictionary: *mut ArrowArray,
    release: Option<unsafe extern "C" fn(*mut ArrowArray)>,
    private_data: *mut c_void,
}

#[repr(C)]
struct ArrowArrayStream {
    get_schema: Option<unsafe extern "C" fn(*mut ArrowArrayStream, *mut ArrowSchema) -> c_int>,
    get_next: Option<unsafe extern "C" fn(*mut ArrowArrayStream, *mut ArrowArray) -> c_int>,
    get_last_error: Option<unsafe extern "C" fn(*mut ArrowArrayStream) -> *const c_char>,
    release: Option<unsafe extern "C" fn(*mut ArrowArrayStream)>,
    private_data: *mut c_void,
}

/// What the three structs share. A struct whose `release` is NULL is released:
/// it owns nothing, and its other fields must not be read.
trait CStruct: Sized {
    /// The name of a PyCapsule that holds this struct.
    const CAPSULE: &'static CStr;
    fn released() -> Self;
    fn is_released(&self) -> bool;
}

macro_rules! c_struct {
    ($($name:ident: $capsule:literal),*) => {$(
        impl CStruct for $name {
            const CAPSULE: &'static CStr = $capsule;

            fn released() -> Self {
                // SAFETY: zero is a valid value of every field: a NULL pointer,
                // the integer 0 or `None`.
                unsafe { std::mem::zeroed() }
            }

            fn is_released(&self) -> bool {
                self.release.is_none()
            }
        }

        impl Drop for $name {
            fn drop(&mut self) {
                if let Some(release) = self.release {
                    // SAFETY: the struct is not released and is not used again.
                    unsafe { release(self) }
                }
            }
        }

        // SAFETY: the interface ties a struct to no thread; it only asks that
        // calls on a stream do not overlap, and `&mut` or ownership ensures it.
        unsafe impl Send for $name {}
    )*};
}

c_struct!(ArrowSchema: c"arrow_schema", ArrowArray: c"arrow_array", ArrowArrayStream: c"arrow_array_stream");

/// Moves the struct out of `capsule`, which keeps a released one, or `None` if
/// it is not a capsule of this struct or was consumed before.
fn take<T: CStruct>(capsule: &Bound<'_, PyAny>) -> Option<T> {
    let capsule = capsule.cast::<PyCapsule>().ok()?;
    let ptr = capsule.pointer_checked(Some(T::CAPSULE)).ok()?;
    // SAFETY: the PyCapsule interface reserves this name for a pointer to an
    // initialised `T`, and allows the consumer to move the struct out.
    let value = unsafe { ptr::replace(ptr.cast::<T>().as_ptr(), T::released()) };
    (!value.is_released()).then_some(value)
}

type Value = fn(&Location) -> Option<i32>;

const DATE: &CStr = c"tdD";
const INT: &CStr = c"i";
const BOOL: &CStr = c"b";

/// Name, Arrow format and value of each column. A name that `dimension` also
/// has means the same there.
const COLUMNS: [(&CStr, &CStr, Value); 33] = [
    (c"date", DATE, |l| day(l.date)),
    (c"fiscal_year", INT, |l| Some(l.year.year)),
    (c"quarter", INT, |l| int(l.quarter.index)),
    (c"period", INT, |l| int(l.period.index)),
    (c"week", INT, |l| int(l.week.index)),
    (c"day_of_year", INT, |l| int(Some(l.day_of_year))),
    (c"day_of_quarter", INT, |l| int(Some(l.day_of_quarter))),
    (c"day_of_period", INT, |l| int(Some(l.day_of_period))),
    (c"day_of_week", INT, |l| int(Some(l.day_of_week))),
    (c"year_start", DATE, |l| day(l.year.start)),
    (c"year_end_exclusive", DATE, |l| day(l.year.end_exclusive)),
    (c"year_last_day", DATE, |l| day(l.year.last_day())),
    (c"quarter_start", DATE, |l| day(l.quarter.start)),
    (c"quarter_end_exclusive", DATE, |l| {
        day(l.quarter.end_exclusive)
    }),
    (c"quarter_last_day", DATE, |l| day(l.quarter.last_day())),
    (c"period_start", DATE, |l| day(l.period.start)),
    (c"period_end_exclusive", DATE, |l| {
        day(l.period.end_exclusive)
    }),
    (c"period_last_day", DATE, |l| day(l.period.last_day())),
    (c"week_start", DATE, |l| day(l.week.start)),
    (c"week_end_exclusive", DATE, |l| day(l.week.end_exclusive)),
    (c"week_last_day", DATE, |l| day(l.week.last_day())),
    (c"year_has_extra_week", BOOL, |l| {
        flag(l.year.has_extra_week)
    }),
    (c"quarter_has_extra_week", BOOL, |l| {
        flag(l.quarter.has_extra_week)
    }),
    (c"period_has_extra_week", BOOL, |l| {
        flag(l.period.has_extra_week)
    }),
    (c"week_is_extra_week", BOOL, |l| flag(l.week.has_extra_week)),
    (c"days_in_year", INT, |l| int(Some(l.year.days))),
    (c"days_in_quarter", INT, |l| int(Some(l.quarter.days))),
    (c"days_in_period", INT, |l| int(Some(l.period.days))),
    (c"days_in_week", INT, |l| int(Some(l.week.days))),
    (c"year_weeks", INT, |l| int(l.year.weeks)),
    (c"quarter_weeks", INT, |l| int(l.quarter.weeks)),
    (c"period_weeks", INT, |l| int(l.period.weeks)),
    (c"week_weeks", INT, |l| int(l.week.weeks)),
];

/// Days from 0001-01-01, `Date::MIN`, to 1970-01-01, where date32 counts from.
const UNIX_EPOCH: i32 = 719_162;

fn day(date: Date) -> Option<i32> {
    Some(Date::MIN.days_until(date) - UNIX_EPOCH)
}

fn int(value: Option<u32>) -> Option<i32> {
    // Every count is at most the number of days in the years 1 to 9999.
    value.map(|v| v as i32)
}

fn flag(value: bool) -> Option<i32> {
    Some(i32::from(value))
}

enum Values {
    Int(Vec<i32>),
    Bits(Vec<u8>),
}

struct Column {
    values: Values,
    valid: Vec<u8>,
    nulls: i64,
}

impl Column {
    fn new(format: &CStr, rows: usize) -> Column {
        let bytes = rows.div_ceil(8);
        Column {
            values: if format == BOOL {
                Values::Bits(vec![0; bytes])
            } else {
                Values::Int(vec![0; rows])
            },
            valid: vec![0; bytes],
            nulls: 0,
        }
    }

    fn set(&mut self, row: usize, value: Option<i32>) {
        let Some(value) = value else {
            self.nulls += 1;
            return;
        };
        self.valid[row / 8] |= 1 << (row % 8);
        match &mut self.values {
            Values::Int(ints) => ints[row] = value,
            Values::Bits(bits) => bits[row / 8] |= (value as u8) << (row % 8),
        }
    }
}

/// The result for one chunk of the input. Its buffers never change once built.
struct Batch {
    rows: usize,
    columns: Vec<Column>,
}

fn invalid(message: String, hint: &str) -> String {
    json::errors_json(&[Error {
        code: ErrorCode::InvalidArgument,
        path: "dates".into(),
        message,
        hint: Some(hint.into()),
        details: None,
    }])
}

fn malformed(what: &str) -> String {
    invalid(
        format!("dates broke the Arrow C data interface: {what}"),
        "report it to the library that made the column",
    )
}

const ONE_COLUMN: &str =
    "pass one Arrow column of type date32, such as a Polars Series or a pyarrow Array";

/// An exported column, moved out of its capsules.
enum Input {
    Array(ArrowSchema, ArrowArray),
    Stream(ArrowArrayStream),
}

impl Input {
    /// `Ok(None)` if `dates` exports no Arrow data. An exception that `dates`
    /// itself raises is passed on.
    fn export(dates: &Bound<'_, PyAny>) -> PyResult<Option<Input>> {
        if dates.hasattr("__arrow_c_stream__")? {
            let capsule = dates.call_method0("__arrow_c_stream__")?;
            return Ok(take(&capsule).map(Input::Stream));
        }
        if dates.hasattr("__arrow_c_array__")? {
            let pair = dates.call_method0("__arrow_c_array__")?;
            if let Ok((schema, array)) = pair.extract::<(Bound<'_, PyAny>, Bound<'_, PyAny>)>() {
                return Ok(take(&schema)
                    .zip(take(&array))
                    .map(|(s, a)| Input::Array(s, a)));
            }
        }
        Ok(None)
    }

    /// Locates every date, one batch per chunk. The errors are the core's JSON.
    fn locate(self, cal: &FiscalCalendar) -> Result<Vec<Batch>, String> {
        let mut stream = match self {
            Input::Array(schema, array) => {
                check_type(&schema)?;
                return Ok(vec![locate_chunk(cal, &array, 0)?]);
            }
            Input::Stream(stream) => stream,
        };
        let (Some(get_schema), Some(get_next)) = (stream.get_schema, stream.get_next) else {
            return Err(malformed("the stream has no callbacks"));
        };
        let mut schema = ArrowSchema::released();
        // SAFETY: `stream` is not released, and `schema` may be overwritten.
        let code = unsafe { get_schema(&mut stream, &mut schema) };
        if code != 0 {
            return Err(stream_error(&mut stream, code));
        }
        check_type(&schema)?;
        let (mut batches, mut first_row) = (Vec::new(), 0);
        loop {
            let mut array = ArrowArray::released();
            // SAFETY: as above.
            let code = unsafe { get_next(&mut stream, &mut array) };
            if code != 0 {
                return Err(stream_error(&mut stream, code));
            }
            if array.is_released() {
                return Ok(batches);
            }
            let batch = locate_chunk(cal, &array, first_row)?;
            first_row += batch.rows;
            batches.push(batch);
        }
    }
}

/// The error of the stream's last call, which returned `code`.
fn stream_error(stream: &mut ArrowArrayStream, code: c_int) -> String {
    let text = match stream.get_last_error {
        // SAFETY: the last call on this stream, which is not released, failed.
        Some(get_last_error) => unsafe { get_last_error(stream) },
        None => ptr::null(),
    };
    let text = if text.is_null() {
        format!("error {code}")
    } else {
        // SAFETY: the interface returns NULL or a NUL-terminated string that
        // is valid until the next call on the stream.
        unsafe { CStr::from_ptr(text) }
            .to_string_lossy()
            .into_owned()
    };
    invalid(
        format!("reading the Arrow stream failed: {text}"),
        "the message is from the library that made the column",
    )
}

fn check_type(schema: &ArrowSchema) -> Result<(), String> {
    if schema.is_released() || schema.format.is_null() {
        return Err(malformed("the schema has no format"));
    }
    // SAFETY: the format of a schema that is not released is a NUL-terminated
    // string that lives as long as the schema.
    let format = unsafe { CStr::from_ptr(schema.format) };
    if !schema.dictionary.is_null() {
        return Err(invalid(
            "dates is dictionary-encoded".into(),
            "decode the column to date32",
        ));
    }
    if format == DATE {
        return Ok(());
    }
    if format.to_bytes().starts_with(b"ts") {
        return Err(json::timestamp_rejected("dates"));
    }
    Err(invalid(
        format!(
            "dates has the Arrow format \"{}\", not \"tdD\" (date32)",
            format.to_string_lossy()
        ),
        ONE_COLUMN,
    ))
}

/// Locates one chunk of a date32 column whose first row is row `first_row`.
fn locate_chunk(
    cal: &FiscalCalendar,
    array: &ArrowArray,
    first_row: usize,
) -> Result<Batch, String> {
    let (Ok(rows), Ok(offset)) = (usize::try_from(array.length), usize::try_from(array.offset))
    else {
        return Err(malformed("a negative length or offset"));
    };
    if array.is_released() || array.n_buffers != 2 || array.buffers.is_null() {
        return Err(malformed("a date32 array must have two buffers"));
    }
    // SAFETY: `buffers` points to `n_buffers` pointers, and that is 2.
    let [validity, values] = unsafe { *array.buffers.cast::<[*const u8; 2]>() };
    let values: &[[u8; 4]] = if rows == 0 {
        &[]
    } else if values.is_null() {
        return Err(malformed("the values buffer is NULL"));
    } else {
        // SAFETY: the buffer holds `offset + rows` values of 4 bytes, lives as
        // long as `array` and is not written to. Bytes need no alignment,
        // which the interface only recommends.
        unsafe { slice::from_raw_parts(values.cast::<[u8; 4]>().add(offset), rows) }
    };
    let is_valid = |row: usize| {
        let bit = offset + row;
        // SAFETY: a validity bitmap that is not NULL holds `offset + rows` bits.
        validity.is_null() || unsafe { *validity.add(bit / 8) } >> (bit % 8) & 1 == 1
    };

    let mut columns: Vec<Column> = COLUMNS
        .iter()
        .map(|(_, format, _)| Column::new(format, rows))
        .collect();
    for (row, bytes) in values.iter().enumerate() {
        let location = if is_valid(row) {
            Some(locate_day(
                cal,
                i32::from_ne_bytes(*bytes),
                first_row + row,
            )?)
        } else {
            None
        };
        for (column, (_, _, value)) in columns.iter_mut().zip(&COLUMNS) {
            column.set(row, location.as_ref().and_then(value));
        }
    }
    Ok(Batch { rows, columns })
}

/// Locates the day `days` after 1970-01-01, which is in row `row`.
fn locate_day(cal: &FiscalCalendar, days: i32, row: usize) -> Result<Location, String> {
    let error = match Date::MIN.checked_add_days(i64::from(days) + i64::from(UNIX_EPOCH)) {
        Some(date) => match cal.locate(date) {
            Ok(location) => return Ok(location),
            Err(error) => Error {
                path: format!("dates[{row}]"),
                ..error
            },
        },
        None => Error {
            code: ErrorCode::OutOfRange,
            path: format!("dates[{row}]"),
            message: format!("{days} days from 1970-01-01 is outside the years 0001-9999"),
            hint: None,
            details: None,
        },
    };
    Err(json::errors_json(&[error]))
}

/// The result of `locate_arrow`: a table that exports itself as an Arrow
/// stream of record batches, any number of times.
#[pyclass(frozen, module = "fiscalclock")]
pub struct LocateColumns(Arc<Vec<Batch>>);

impl LocateColumns {
    /// `Err` holds the errors JSON.
    pub fn new(cal: &FiscalCalendar, dates: &Bound<'_, PyAny>) -> PyResult<Result<Self, String>> {
        let Some(input) = Input::export(dates)? else {
            return Ok(Err(invalid(
                "dates does not export an Arrow column".into(),
                ONE_COLUMN,
            )));
        };
        // Reading the stream may run code that needs the GIL on another thread.
        let batches = dates.py().detach(|| input.locate(cal));
        Ok(batches.map(|b| LocateColumns(Arc::new(b))))
    }
}

#[pymethods]
impl LocateColumns {
    /// Exports the table as a PyCapsule named "arrow_array_stream".
    ///
    /// `requested_schema` is ignored: a producer that cannot convert returns
    /// its own schema.
    #[pyo3(signature = (requested_schema=None))]
    fn __arrow_c_stream__<'py>(
        &self,
        py: Python<'py>,
        requested_schema: Option<&Bound<'py, PyAny>>,
    ) -> PyResult<Bound<'py, PyCapsule>> {
        let _ = requested_schema;
        let cursor = Box::new(Cursor {
            batches: Arc::clone(&self.0),
            next: 0,
        });
        let stream = ArrowArrayStream {
            get_schema: Some(get_schema),
            get_next: Some(get_next),
            get_last_error: Some(get_last_error),
            release: Some(release_stream),
            private_data: Box::into_raw(cursor).cast(),
        };
        PyCapsule::new_with_value(py, stream, ArrowArrayStream::CAPSULE)
    }
}

/// The private data of an exported stream.
struct Cursor {
    batches: Arc<Vec<Batch>>,
    next: usize,
}

unsafe extern "C" fn get_schema(_: *mut ArrowArrayStream, out: *mut ArrowSchema) -> c_int {
    let columns = COLUMNS
        .iter()
        .map(|(name, format, _)| schema(format, name, Vec::new()))
        .collect();
    // SAFETY: the caller passes a struct to overwrite.
    unsafe { out.write(schema(c"+s", c"", columns)) };
    0
}

unsafe extern "C" fn get_next(stream: *mut ArrowArrayStream, out: *mut ArrowArray) -> c_int {
    // SAFETY: the stream is one of ours and not released, and the caller does
    // not overlap calls on it.
    let cursor = unsafe { &mut *(*stream).private_data.cast::<Cursor>() };
    let array = match cursor.batches.get(cursor.next) {
        Some(batch) => export_batch(&cursor.batches, batch),
        None => ArrowArray::released(),
    };
    cursor.next += 1;
    // SAFETY: the caller passes a struct to overwrite.
    unsafe { out.write(array) };
    0
}

unsafe extern "C" fn get_last_error(_: *mut ArrowArrayStream) -> *const c_char {
    // The callbacks above never fail.
    ptr::null()
}

unsafe extern "C" fn release_stream(stream: *mut ArrowArrayStream) {
    // SAFETY: the stream is one of ours and not released, so this pointer came
    // from `Box::into_raw` and is freed once.
    unsafe {
        drop(Box::from_raw((*stream).private_data.cast::<Cursor>()));
        (*stream).release = None;
    }
}

/// Moves each child to the heap, where the interface wants a pointer to it.
fn boxed<T>(children: Vec<T>) -> Vec<*mut T> {
    children
        .into_iter()
        .map(|child| Box::into_raw(Box::new(child)))
        .collect()
}

/// Frees what [`boxed`] made. Dropping a child releases it, unless the consumer
/// moved it out and so marked it released.
///
/// # Safety
///
/// `children` came from `boxed` and is not used again.
unsafe fn free<T>(children: &[*mut T]) {
    for &child in children {
        // SAFETY: the caller's promise.
        drop(unsafe { Box::from_raw(child) });
    }
}

fn schema(format: &'static CStr, name: &'static CStr, children: Vec<ArrowSchema>) -> ArrowSchema {
    const NULLABLE: i64 = 2;
    let mut children = Box::new(boxed(children));
    ArrowSchema {
        format: format.as_ptr(),
        name: name.as_ptr(),
        metadata: ptr::null(),
        flags: if children.is_empty() { NULLABLE } else { 0 },
        n_children: children.len() as i64,
        children: children.as_mut_ptr(),
        dictionary: ptr::null_mut(),
        release: Some(release_schema),
        private_data: Box::into_raw(children).cast(),
    }
}

unsafe extern "C" fn release_schema(schema: *mut ArrowSchema) {
    // SAFETY: the schema is one of ours and not released, so `private_data`
    // came from `Box::into_raw` in `schema` and is freed once.
    unsafe {
        let children = Box::from_raw((*schema).private_data.cast::<Vec<*mut ArrowSchema>>());
        free(&children);
        (*schema).release = None;
    }
}

/// The private data of an exported array. `_batches` keeps the buffers alive.
struct ArrayData {
    buffers: Vec<*const c_void>,
    children: Vec<*mut ArrowArray>,
    _batches: Arc<Vec<Batch>>,
}

fn export_batch(batches: &Arc<Vec<Batch>>, batch: &Batch) -> ArrowArray {
    let columns = batch
        .columns
        .iter()
        .map(|column| {
            let values = match &column.values {
                Values::Int(ints) => ints.as_ptr().cast(),
                Values::Bits(bits) => bits.as_ptr().cast(),
            };
            let buffers = vec![column.valid.as_ptr().cast(), values];
            array(batches, batch.rows, column.nulls, buffers, Vec::new())
        })
        .collect();
    // A struct array has one buffer, its validity; every row of a table is valid.
    array(batches, batch.rows, 0, vec![ptr::null()], columns)
}

fn array(
    batches: &Arc<Vec<Batch>>,
    rows: usize,
    nulls: i64,
    buffers: Vec<*const c_void>,
    children: Vec<ArrowArray>,
) -> ArrowArray {
    let mut data = Box::new(ArrayData {
        buffers,
        children: boxed(children),
        _batches: Arc::clone(batches),
    });
    ArrowArray {
        length: rows as i64,
        null_count: nulls,
        offset: 0,
        n_buffers: data.buffers.len() as i64,
        n_children: data.children.len() as i64,
        buffers: data.buffers.as_mut_ptr(),
        children: data.children.as_mut_ptr(),
        dictionary: ptr::null_mut(),
        release: Some(release_array),
        private_data: Box::into_raw(data).cast(),
    }
}

unsafe extern "C" fn release_array(array: *mut ArrowArray) {
    // SAFETY: the array is one of ours and not released, so `private_data`
    // came from `Box::into_raw` in `array` and is freed once.
    unsafe {
        let data = Box::from_raw((*array).private_data.cast::<ArrayData>());
        free(&data.children);
        (*array).release = None;
    }
}
