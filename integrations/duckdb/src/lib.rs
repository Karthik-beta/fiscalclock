// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! A trial DuckDB extension (ADR-0058, Proposed). It is not released.
//!
//! - `fiscal_dimension(definition, start, end_exclusive)`: the rows of the core's `dimension`.
//! - `fiscal_period_json(definition, date)`: the period of the core's `locate`, as its JSON.
//! - `fiscal_describe(definition)`: the text of the core's `describe`.
//!
//! All calendar logic is the core's. This crate converts between DuckDB's types
//! and the core's JSON API.

use std::collections::HashMap;
use std::ffi::{CStr, CString, c_char, c_void};
use std::sync::atomic::{AtomicUsize, Ordering};

use fiscalclock_core::{FIXED_COLUMNS, FiscalCalendar, json};
use libduckdb_sys as ffi;
use serde_json::{Map, Value, value::RawValue};

// A panic in one of the `extern "C"` functions below aborts the process, so
// none of them unwraps or indexes anything that a user's input can change.

fn calendar(definition: &str) -> Result<FiscalCalendar, String> {
    FiscalCalendar::from_json(definition).map_err(|e| json::errors_json(e.as_slice()))
}

/// Runs a core operation; its `{"errors":[…]}` becomes the SQL error.
fn call(cal: &FiscalCalendar, op: &str, args: Value) -> Result<String, String> {
    let out = cal.call_json(op, &args.to_string());
    if out.starts_with("{\"errors\":") {
        return Err(out);
    }
    Ok(out)
}

fn c_string(text: &str) -> CString {
    // The core escapes control characters, so none of its text holds a NUL.
    CString::new(text).unwrap_or_default()
}

fn column_type(name: &str) -> ffi::duckdb_type {
    match name {
        _ if name.starts_with("label_") || name == "calendar_id" => {
            ffi::DUCKDB_TYPE_DUCKDB_TYPE_VARCHAR
        }
        "year_has_extra_week" | "period_has_extra_week" | "week_is_extra_week" => {
            ffi::DUCKDB_TYPE_DUCKDB_TYPE_BOOLEAN
        }
        _ if name == "date" || name.ends_with("_start") || name.ends_with("_last_day") => {
            ffi::DUCKDB_TYPE_DUCKDB_TYPE_DATE
        }
        _ => ffi::DUCKDB_TYPE_DUCKDB_TYPE_BIGINT,
    }
}

/// The core's `YYYY-MM-DD` as a DuckDB date; DuckDB does the conversion.
fn to_date(iso: &str) -> Result<ffi::duckdb_date, String> {
    let mut parts = iso.split('-').map(str::parse::<i32>);
    let mut next = || {
        parts
            .next()
            .and_then(Result::ok)
            .ok_or("the core returned a malformed date")
    };
    let date = ffi::duckdb_date_struct {
        year: next()?,
        month: next()? as i8,
        day: next()? as i8,
    };
    // SAFETY: a pure conversion of a valid civil date.
    Ok(unsafe { ffi::duckdb_to_date(date) })
}

/// A DuckDB date as `YYYY-MM-DD`. The core rejects what is not one.
fn iso_date(date: ffi::duckdb_date) -> String {
    // SAFETY: pure conversions of a date value.
    unsafe {
        if !ffi::duckdb_is_finite_date(date) {
            return "infinity".into();
        }
        let d = ffi::duckdb_from_date(date);
        format!("{:04}-{:02}-{:02}", d.year, d.month, d.day)
    }
}

/// Runs `f` with a new logical type of `kind`.
unsafe fn with_type(kind: ffi::duckdb_type, f: impl FnOnce(ffi::duckdb_logical_type)) {
    unsafe {
        let mut logical = ffi::duckdb_create_logical_type(kind);
        f(logical);
        ffi::duckdb_destroy_logical_type(&mut logical);
    }
}

/// Frees what [`Box::into_raw`] gave DuckDB to keep.
unsafe extern "C" fn drop_box<T>(data: *mut c_void) {
    drop(unsafe { Box::from_raw(data.cast::<T>()) });
}

unsafe fn write_string(vector: ffi::duckdb_vector, row: usize, text: &str) {
    unsafe {
        ffi::duckdb_vector_assign_string_element_len(
            vector,
            row as u64,
            text.as_ptr().cast::<c_char>(),
            text.len() as u64,
        );
    }
}

unsafe fn set_null(vector: ffi::duckdb_vector, row: usize) {
    unsafe {
        ffi::duckdb_vector_ensure_validity_writable(vector);
        ffi::duckdb_validity_set_row_invalid(ffi::duckdb_vector_get_validity(vector), row as u64);
    }
}

struct Rows {
    columns: Vec<(String, ffi::duckdb_type)>,
    rows: Vec<Map<String, Value>>,
}

/// The argument at `index` as text; DuckDB has already cast it to its type.
unsafe fn parameter(info: ffi::duckdb_bind_info, index: u64) -> Result<String, String> {
    unsafe {
        let mut value = ffi::duckdb_bind_get_parameter(info, index);
        let mut text = None;
        if !ffi::duckdb_is_null_value(value) {
            let chars = ffi::duckdb_get_varchar(value);
            if !chars.is_null() {
                text = Some(CStr::from_ptr(chars).to_string_lossy().into_owned());
                ffi::duckdb_free(chars.cast());
            }
        }
        ffi::duckdb_destroy_value(&mut value);
        text.ok_or_else(|| "fiscal_dimension arguments must not be NULL".into())
    }
}

unsafe fn dimension_rows(info: ffi::duckdb_bind_info) -> Result<Rows, String> {
    let (definition, start, end) = unsafe {
        (
            parameter(info, 0)?,
            parameter(info, 1)?,
            parameter(info, 2)?,
        )
    };
    let cal = calendar(&definition)?;
    let args = serde_json::json!({"start": start, "end_exclusive": end});
    let rows = serde_json::from_str(&call(&cal, "dimension", args)?).map_err(|e| e.to_string())?;
    let columns = FIXED_COLUMNS
        .iter()
        .map(|name| (*name).to_string())
        .chain(cal.label_columns())
        .map(|name| {
            let kind = column_type(&name);
            (name, kind)
        })
        .collect();
    Ok(Rows { columns, rows })
}

unsafe extern "C" fn dimension_bind(info: ffi::duckdb_bind_info) {
    unsafe {
        match dimension_rows(info) {
            Ok(data) => {
                for (name, kind) in &data.columns {
                    let name = c_string(name);
                    with_type(*kind, |t| {
                        ffi::duckdb_bind_add_result_column(info, name.as_ptr(), t);
                    });
                }
                let data = Box::into_raw(Box::new(data));
                ffi::duckdb_bind_set_bind_data(info, data.cast(), Some(drop_box::<Rows>));
            }
            Err(e) => ffi::duckdb_bind_set_error(info, c_string(&e).as_ptr()),
        }
    }
}

/// The state is the number of rows already handed out.
unsafe extern "C" fn dimension_init(info: ffi::duckdb_init_info) {
    let next = Box::into_raw(Box::new(AtomicUsize::new(0)));
    unsafe {
        ffi::duckdb_init_set_init_data(info, next.cast(), Some(drop_box::<AtomicUsize>));
    }
}

unsafe fn write_rows(
    data: &Rows,
    start: usize,
    output: ffi::duckdb_data_chunk,
) -> Result<(), String> {
    unsafe {
        let size = ffi::duckdb_vector_size() as usize;
        let rows = &data.rows[start.min(data.rows.len())..];
        let rows = &rows[..rows.len().min(size)];
        for (c, (name, kind)) in data.columns.iter().enumerate() {
            let vector = ffi::duckdb_data_chunk_get_vector(output, c as u64);
            // Each value goes into a vector of the type that column_type
            // declared, at a row below the chunk's size.
            let values = ffi::duckdb_vector_get_data(vector);
            for (i, row) in rows.iter().enumerate() {
                match row.get(name).unwrap_or(&Value::Null) {
                    Value::Null => set_null(vector, i),
                    Value::Bool(b) => values.cast::<bool>().add(i).write(*b),
                    Value::Number(n) => {
                        let n = n.as_i64().ok_or("the core returned a non-integer")?;
                        values.cast::<i64>().add(i).write(n);
                    }
                    Value::String(s) if *kind == ffi::DUCKDB_TYPE_DUCKDB_TYPE_DATE => {
                        values.cast::<ffi::duckdb_date>().add(i).write(to_date(s)?);
                    }
                    Value::String(s) => write_string(vector, i, s),
                    _ => return Err("the core returned a nested value".into()),
                }
            }
        }
        ffi::duckdb_data_chunk_set_size(output, rows.len() as u64);
    }
    Ok(())
}

unsafe extern "C" fn dimension_scan(
    info: ffi::duckdb_function_info,
    output: ffi::duckdb_data_chunk,
) {
    unsafe {
        let data = &*ffi::duckdb_function_get_bind_data(info).cast::<Rows>();
        let next = &*ffi::duckdb_function_get_init_data(info).cast::<AtomicUsize>();
        let start = next.fetch_add(ffi::duckdb_vector_size() as usize, Ordering::Relaxed);
        if let Err(e) = write_rows(data, start, output) {
            ffi::duckdb_function_set_error(info, c_string(&e).as_ptr());
        }
    }
}

/// One member of a core result, as the JSON text the core wrote.
fn member(result: &str, name: &str) -> Result<String, String> {
    let members: HashMap<&str, &RawValue> =
        serde_json::from_str(result).map_err(|e| e.to_string())?;
    let value = members
        .get(name)
        .ok_or_else(|| format!("the core returned no {name}"))?;
    Ok(value.get().to_string())
}

/// Writes `answer(calendar, row)` for each row whose first argument is the
/// definition; a NULL argument gives NULL out.
unsafe fn write_scalar(
    input: ffi::duckdb_data_chunk,
    output: ffi::duckdb_vector,
    answer: impl Fn(&FiscalCalendar, usize) -> Result<String, String>,
) -> Result<(), String> {
    unsafe {
        let len = ffi::duckdb_data_chunk_get_size(input) as usize;
        let columns = ffi::duckdb_data_chunk_get_column_count(input);
        let definitions = ffi::duckdb_data_chunk_get_vector(input, 0);
        let valid = |column, row| {
            let vector = ffi::duckdb_data_chunk_get_vector(input, column);
            ffi::duckdb_validity_row_is_valid(ffi::duckdb_vector_get_validity(vector), row)
        };
        // Validating a definition costs more than a lookup, and a query usually
        // has one, so keep the last one for this chunk.
        let mut last: Option<(String, FiscalCalendar)> = None;
        for i in 0..len {
            if !(0..columns).all(|column| valid(column, i as u64)) {
                set_null(output, i);
                continue;
            }
            // The signature gives a VARCHAR vector of `len` rows.
            let mut text = *ffi::duckdb_vector_get_data(definitions)
                .cast::<ffi::duckdb_string_t>()
                .add(i);
            let bytes = std::slice::from_raw_parts(
                ffi::duckdb_string_t_data(&mut text).cast::<u8>(),
                ffi::duckdb_string_t_length(text) as usize,
            );
            let definition = String::from_utf8_lossy(bytes).into_owned();
            let cal = match &mut last {
                Some((previous, cal)) if *previous == definition => cal,
                _ => {
                    let cal = calendar(&definition)?;
                    &mut last.insert((definition, cal)).1
                }
            };
            write_string(output, i, &answer(cal, i)?);
        }
    }
    Ok(())
}

unsafe extern "C" fn period_json(
    info: ffi::duckdb_function_info,
    input: ffi::duckdb_data_chunk,
    output: ffi::duckdb_vector,
) {
    unsafe {
        let dates = ffi::duckdb_data_chunk_get_vector(input, 1);
        let answer = |cal: &FiscalCalendar, row: usize| -> Result<String, String> {
            // The signature gives a DATE vector, and the row is in the chunk.
            let date = *ffi::duckdb_vector_get_data(dates)
                .cast::<ffi::duckdb_date>()
                .add(row);
            let location = call(cal, "locate", serde_json::json!({"date": iso_date(date)}))?;
            member(&location, "period")
        };
        if let Err(e) = write_scalar(input, output, answer) {
            ffi::duckdb_scalar_function_set_error(info, c_string(&e).as_ptr());
        }
    }
}

unsafe extern "C" fn describe(
    info: ffi::duckdb_function_info,
    input: ffi::duckdb_data_chunk,
    output: ffi::duckdb_vector,
) {
    let answer = |cal: &FiscalCalendar, _: usize| -> Result<String, String> {
        let described = call(cal, "describe", serde_json::json!({}))?;
        serde_json::from_str(&member(&described, "description")?).map_err(|e| e.to_string())
    };
    unsafe {
        if let Err(e) = write_scalar(input, output, answer) {
            ffi::duckdb_scalar_function_set_error(info, c_string(&e).as_ptr());
        }
    }
}

/// Registers a scalar function that returns VARCHAR.
unsafe fn register_scalar(
    connection: ffi::duckdb_connection,
    name: &CStr,
    parameters: &[ffi::duckdb_type],
    function: ffi::duckdb_scalar_function_t,
) -> bool {
    unsafe {
        let mut scalar = ffi::duckdb_create_scalar_function();
        ffi::duckdb_scalar_function_set_name(scalar, name.as_ptr());
        for kind in parameters {
            with_type(*kind, |t| {
                ffi::duckdb_scalar_function_add_parameter(scalar, t)
            });
        }
        with_type(ffi::DUCKDB_TYPE_DUCKDB_TYPE_VARCHAR, |t| {
            ffi::duckdb_scalar_function_set_return_type(scalar, t);
        });
        ffi::duckdb_scalar_function_set_function(scalar, function);
        let registered = ffi::duckdb_register_scalar_function(connection, scalar);
        ffi::duckdb_destroy_scalar_function(&mut scalar);
        registered == ffi::DuckDBSuccess
    }
}

unsafe fn register(connection: ffi::duckdb_connection) -> Result<(), &'static str> {
    use ffi::{DUCKDB_TYPE_DUCKDB_TYPE_DATE as DATE, DUCKDB_TYPE_DUCKDB_TYPE_VARCHAR as VARCHAR};
    unsafe {
        let mut table = ffi::duckdb_create_table_function();
        ffi::duckdb_table_function_set_name(table, c"fiscal_dimension".as_ptr());
        for kind in [VARCHAR, DATE, DATE] {
            with_type(kind, |t| ffi::duckdb_table_function_add_parameter(table, t));
        }
        ffi::duckdb_table_function_set_bind(table, Some(dimension_bind));
        ffi::duckdb_table_function_set_init(table, Some(dimension_init));
        ffi::duckdb_table_function_set_function(table, Some(dimension_scan));
        let registered = ffi::duckdb_register_table_function(connection, table);
        ffi::duckdb_destroy_table_function(&mut table);
        if registered != ffi::DuckDBSuccess {
            return Err("could not register fiscal_dimension");
        }

        let parameters = [VARCHAR, DATE];
        if !register_scalar(
            connection,
            c"fiscal_period_json",
            &parameters,
            Some(period_json),
        ) {
            return Err("could not register fiscal_period_json");
        }
        if !register_scalar(connection, c"fiscal_describe", &[VARCHAR], Some(describe)) {
            return Err("could not register fiscal_describe");
        }
    }
    Ok(())
}

unsafe fn load(
    info: ffi::duckdb_extension_info,
    access: *const ffi::duckdb_extension_access,
) -> Result<bool, &'static str> {
    unsafe {
        // The oldest DuckDB C API this build asks for. DuckDB refuses the load,
        // with its own message, if it is older.
        if !ffi::duckdb_rs_extension_api_init(info, access, "v1.5.6")? {
            return Ok(false);
        }
        let database = (*access).get_database.ok_or("no get_database")?(info);
        if database.is_null() {
            return Ok(false);
        }
        let mut connection: ffi::duckdb_connection = std::ptr::null_mut();
        if ffi::duckdb_connect(*database, &mut connection) != ffi::DuckDBSuccess {
            return Err("could not connect to the database");
        }
        let registered = register(connection);
        ffi::duckdb_disconnect(&mut connection);
        registered.map(|()| true)
    }
}

/// The entry point DuckDB calls on `LOAD`.
///
/// # Safety
///
/// Only DuckDB's extension loader may call this, with its own pointers.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn fiscalclock_init_c_api(
    info: ffi::duckdb_extension_info,
    access: *const ffi::duckdb_extension_access,
) -> bool {
    unsafe {
        load(info, access).unwrap_or_else(|e| {
            if let Some(set_error) = (*access).set_error {
                set_error(info, c_string(e).as_ptr());
            }
            false
        })
    }
}
