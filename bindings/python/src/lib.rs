// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! The compiled half of the `fiscalclock` Python package.
//!
//! It passes JSON text between Python and the Rust core;
//! `python/fiscalclock/__init__.py` converts Python values to and from that
//! JSON. Keeping all logic in the core is what makes every language return
//! byte-identical results. `columns` passes whole columns of dates instead, as
//! bytes.

#![forbid(unsafe_code)]

mod columns;

use fiscalclock::{FiscalCalendar, json};
use pyo3::prelude::*;
use pyo3::types::PyBytes;

/// `fiscalclock::json::validate`.
#[pyfunction]
fn validate(py: Python<'_>, definition: &str) -> String {
    py.detach(|| json::validate(definition))
}

/// `fiscalclock::json::call`.
#[pyfunction]
fn call(py: Python<'_>, definition: &str, op: &str, args: &str) -> String {
    py.detach(|| json::call(definition, op, args))
}

/// `fiscalclock::json::infer`.
#[pyfunction]
fn infer(py: Python<'_>, args: &str) -> String {
    py.detach(|| json::infer(args))
}

/// `fiscalclock::json::timestamp_rejected`.
#[pyfunction]
fn timestamp_rejected(path: &str) -> String {
    json::timestamp_rejected(path)
}

/// `fiscalclock_mcp::reply`, for the stdio loop in `_mcp.py`.
#[pyfunction]
fn mcp_reply(py: Python<'_>, message: &str) -> Option<String> {
    py.detach(|| fiscalclock_mcp::reply(message))
}

type Column<'py> = (&'static str, &'static str, Bound<'py, PyBytes>);

/// A validated calendar, so repeated calls skip validation.
#[pyclass(frozen, module = "fiscalclock._fiscalclock")]
struct Calendar(FiscalCalendar);

#[pymethods]
impl Calendar {
    /// Returns `(calendar, None)`, or `(None, errors)` with the core's errors JSON.
    #[staticmethod]
    fn build(py: Python<'_>, definition: &str) -> (Option<Calendar>, Option<String>) {
        match py.detach(|| FiscalCalendar::from_json(definition)) {
            Ok(cal) => (Some(Calendar(cal)), None),
            Err(errors) => (None, Some(json::errors_json(errors.as_slice()))),
        }
    }

    fn call_json(&self, py: Python<'_>, op: &str, args: &str) -> String {
        py.detach(|| self.0.call_json(op, args))
    }

    /// `columns::locate_days`. Returns `(columns, None)`, each column as its
    /// name, type and values, or `(None, errors)` with the errors JSON.
    fn locate_days<'py>(
        &self,
        py: Python<'py>,
        days: &[u8],
        first_row: usize,
    ) -> (Option<Vec<Column<'py>>>, Option<String>) {
        match py.detach(|| columns::locate_days(&self.0, days, first_row)) {
            Ok(values) => {
                let columns = columns::COLUMNS.iter().zip(values);
                let columns =
                    columns.map(|(&(name, kind, _), v)| (name, kind, PyBytes::new(py, &v)));
                (Some(columns.collect()), None)
            }
            Err(errors) => (None, Some(errors)),
        }
    }

    #[getter]
    fn calendar_id(&self) -> &str {
        self.0.calendar_id()
    }

    #[getter]
    fn canonical_json(&self) -> &str {
        self.0.canonical_json()
    }
}

#[pymodule(gil_used = false)]
fn _fiscalclock(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(validate, m)?)?;
    m.add_function(wrap_pyfunction!(call, m)?)?;
    m.add_function(wrap_pyfunction!(infer, m)?)?;
    m.add_function(wrap_pyfunction!(timestamp_rejected, m)?)?;
    m.add_function(wrap_pyfunction!(mcp_reply, m)?)?;
    m.add("MCP_MAX_MESSAGE_BYTES", fiscalclock_mcp::MAX_MESSAGE_BYTES)?;
    m.add_class::<Calendar>()?;
    m.add("__core_version__", env!("CARGO_PKG_VERSION"))?;
    Ok(())
}
