// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! The Python side of `FiscalCalendar.locate_arrow` (ADR-0057): the
//! [Arrow PyCapsule Interface](https://arrow.apache.org/docs/format/CDataInterface/PyCapsuleInterface.html).
//! `arrow` reads and writes the structs that the capsules hold.

use fiscalclock::FiscalCalendar;
use pyo3::prelude::*;
use pyo3::types::PyCapsule;

use crate::arrow::{self, ArrowArrayStream, CStruct, Input, ONE_COLUMN, Table, invalid};

/// Moves the struct out of `capsule`, which keeps a released one, or `None` if
/// it is not a capsule of this struct or was consumed before.
fn take<T: CStruct>(capsule: &Bound<'_, PyAny>) -> Option<T> {
    let capsule = capsule.cast::<PyCapsule>().ok()?;
    let ptr = capsule.pointer_checked(Some(T::CAPSULE)).ok()?;
    // SAFETY: the PyCapsule interface reserves this name for a pointer to an
    // initialised `T`, and allows the consumer to move the struct out.
    unsafe { arrow::take(ptr.cast::<T>().as_ptr()) }
}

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

/// The result of `locate_arrow`: a table that exports itself as an Arrow
/// stream of record batches, any number of times.
#[pyclass(frozen, module = "fiscalclock")]
pub struct LocateColumns(Table);

impl LocateColumns {
    /// `Err` holds the errors JSON.
    pub fn new(cal: &FiscalCalendar, dates: &Bound<'_, PyAny>) -> PyResult<Result<Self, String>> {
        let Some(input) = export(dates)? else {
            return Ok(Err(invalid(
                "dates does not export an Arrow column".into(),
                ONE_COLUMN,
            )));
        };
        // Reading the stream may run code that needs the GIL on another thread.
        Ok(dates.py().detach(|| input.locate(cal)).map(LocateColumns))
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
        PyCapsule::new_with_value(py, self.0.stream(), ArrowArrayStream::CAPSULE)
    }
}
