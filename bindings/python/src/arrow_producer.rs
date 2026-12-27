// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! A producer of Arrow columns that may break the rules, and a check of what
//! `arrow` does with one. Only the tests below and the fuzz target
//! `fuzz/fuzz_targets/arrow.rs` use it; the package does not contain it.
//!
//! Every pointer it exports is valid and every length that a buffer could have
//! is true, because no consumer can detect a lie about those. Its buffers are
//! exactly as long as the interface asks, so Miri or AddressSanitizer sees any
//! read past them. The dates start at an odd offset, so they are not aligned.

use std::cell::Cell;
use std::ffi::{CStr, CString, c_char, c_int, c_void};
use std::ops::Range;
use std::rc::Rc;
use std::{ptr, slice};

use fiscalclock::{Date, FiscalCalendar, Location};

use crate::arrow::{ArrowArray, ArrowArrayStream, ArrowSchema, CStruct, Input, Table, take};

/// One array: its real buffers, then what the struct says about them.
#[derive(Clone, Debug)]
pub struct Chunk {
    pub days: Vec<i32>,
    /// One flag for each of `days`, or no validity bitmap.
    pub valid: Option<Vec<bool>>,
    pub offset: i64,
    pub length: i64,
    pub null_count: i64,
    pub n_buffers: i64,
    /// `buffers` is NULL.
    pub no_buffers: bool,
    /// The pointer to the values is NULL.
    pub no_values: bool,
}

impl Chunk {
    pub fn new(days: &[i32]) -> Chunk {
        Chunk {
            days: days.to_vec(),
            valid: None,
            offset: 0,
            length: days.len() as i64,
            null_count: -1,
            n_buffers: 2,
            no_buffers: false,
            no_values: false,
        }
    }

    /// The rows to read, or `None` if the struct breaks a rule.
    fn rows(&self) -> Option<Range<usize>> {
        let start = usize::try_from(self.offset).ok()?;
        let end = start.checked_add(usize::try_from(self.length).ok()?)?;
        let bytes = end.checked_mul(4)?;
        let broken = isize::try_from(bytes).is_err()
            || self.n_buffers != 2
            || self.no_buffers
            || (self.no_values && self.length > 0)
            || (self.valid.is_none() && self.null_count > 0);
        (!broken).then_some(start..end)
    }
}

/// A column to export.
#[derive(Clone, Debug)]
pub struct Source {
    /// The Arrow format, or NULL.
    pub format: Option<CString>,
    pub dictionary: bool,
    pub chunks: Vec<Chunk>,
    /// Exports a stream; otherwise the first chunk as an array.
    pub stream: bool,
    /// The call on the stream that fails: 0 is `get_schema`, `n` the `n`th `get_next`.
    pub fails_at: Option<usize>,
    /// What `get_last_error` returns, or NULL.
    pub message: Option<CString>,
}

/// The number of exported structs that are not released.
type Live = Rc<Cell<usize>>;

struct SchemaOwner {
    format: Option<CString>,
    live: Live,
}

struct ArrayOwner {
    buffers: [*const c_void; 2],
    values: Box<[u8]>,
    valid: Option<Box<[u8]>>,
    live: Live,
}

struct StreamOwner {
    source: Source,
    calls: usize,
    live: Live,
}

impl Source {
    pub fn new(chunks: Vec<Chunk>) -> Source {
        Source {
            format: Some(c"tdD".into()),
            dictionary: false,
            chunks,
            stream: true,
            fails_at: None,
            message: None,
        }
    }

    fn export(&self, live: &Live) -> Input {
        if !self.stream {
            return Input::Array(
                export_schema(self, live),
                export_array(&self.chunks[0], live),
            );
        }
        live.set(live.get() + 1);
        let owner = Box::new(StreamOwner {
            source: self.clone(),
            calls: 0,
            live: Rc::clone(live),
        });
        Input::Stream(ArrowArrayStream {
            get_schema: Some(get_schema),
            get_next: Some(get_next),
            get_last_error: Some(get_last_error),
            release: Some(release_stream),
            private_data: Box::into_raw(owner).cast(),
        })
    }
}

fn export_schema(source: &Source, live: &Live) -> ArrowSchema {
    live.set(live.get() + 1);
    let owner = Box::new(SchemaOwner {
        format: source.format.clone(),
        live: Rc::clone(live),
    });
    ArrowSchema {
        format: owner.format.as_ref().map_or(ptr::null(), |f| f.as_ptr()),
        name: c"dates".as_ptr(),
        metadata: ptr::null(),
        flags: 2,
        n_children: 0,
        children: ptr::null_mut(),
        // Never read: a dictionary-encoded column is refused.
        dictionary: if source.dictionary {
            ptr::dangling_mut()
        } else {
            ptr::null_mut()
        },
        release: Some(release_schema),
        private_data: Box::into_raw(owner).cast(),
    }
}

fn export_array(chunk: &Chunk, live: &Live) -> ArrowArray {
    if let Some(rows) = chunk.rows() {
        assert!(rows.end <= chunk.days.len(), "a lie nothing can detect");
    }
    live.set(live.get() + 1);
    let mut values = vec![0];
    values.extend(chunk.days.iter().flat_map(|day| day.to_ne_bytes()));
    let bitmap = |flags: &Vec<bool>| {
        let mut bits = vec![0; flags.len().div_ceil(8)];
        for (i, &flag) in flags.iter().enumerate() {
            bits[i / 8] |= u8::from(flag) << (i % 8);
        }
        bits.into_boxed_slice()
    };
    let mut owner = Box::new(ArrayOwner {
        buffers: [ptr::null(); 2],
        values: values.into_boxed_slice(),
        valid: chunk.valid.as_ref().map(bitmap),
        live: Rc::clone(live),
    });
    if let Some(bits) = &owner.valid {
        owner.buffers[0] = bits.as_ptr().cast();
    }
    if !chunk.no_values {
        owner.buffers[1] = owner.values[1..].as_ptr().cast();
    }
    let owner = Box::into_raw(owner);
    ArrowArray {
        length: chunk.length,
        null_count: chunk.null_count,
        offset: chunk.offset,
        n_buffers: chunk.n_buffers,
        n_children: 0,
        buffers: if chunk.no_buffers {
            ptr::null_mut()
        } else {
            // SAFETY: `owner` is a live allocation; this only takes an address in it.
            unsafe { (&raw mut (*owner).buffers).cast() }
        },
        children: ptr::null_mut(),
        dictionary: ptr::null_mut(),
        release: Some(release_array),
        private_data: owner.cast(),
    }
}

// SAFETY, for the callbacks below: the consumer passes a struct made above that
// it has not released, and a struct to overwrite. A second release is a double
// free, which Miri and AddressSanitizer report.

unsafe extern "C" fn release_schema(schema: *mut ArrowSchema) {
    unsafe {
        let owner = Box::from_raw((*schema).private_data.cast::<SchemaOwner>());
        owner.live.set(owner.live.get() - 1);
        (*schema).release = None;
    }
}

unsafe extern "C" fn release_array(array: *mut ArrowArray) {
    unsafe {
        let owner = Box::from_raw((*array).private_data.cast::<ArrayOwner>());
        owner.live.set(owner.live.get() - 1);
        (*array).release = None;
    }
}

unsafe extern "C" fn release_stream(stream: *mut ArrowArrayStream) {
    unsafe {
        let owner = Box::from_raw((*stream).private_data.cast::<StreamOwner>());
        owner.live.set(owner.live.get() - 1);
        (*stream).release = None;
    }
}

unsafe extern "C" fn get_schema(stream: *mut ArrowArrayStream, out: *mut ArrowSchema) -> c_int {
    unsafe {
        let owner = &*(*stream).private_data.cast::<StreamOwner>();
        if owner.source.fails_at == Some(0) {
            return 5;
        }
        out.write(export_schema(&owner.source, &owner.live));
    }
    0
}

unsafe extern "C" fn get_next(stream: *mut ArrowArrayStream, out: *mut ArrowArray) -> c_int {
    unsafe {
        let owner = &mut *(*stream).private_data.cast::<StreamOwner>();
        owner.calls += 1;
        if owner.source.fails_at == Some(owner.calls) {
            return 5;
        }
        out.write(match owner.source.chunks.get(owner.calls - 1) {
            Some(chunk) => export_array(chunk, &owner.live),
            None => ArrowArray::released(),
        });
    }
    0
}

unsafe extern "C" fn get_last_error(stream: *mut ArrowArrayStream) -> *const c_char {
    let owner = unsafe { &*(*stream).private_data.cast::<StreamOwner>() };
    let message = owner.source.message.as_ref();
    message.map_or(ptr::null(), |m| m.as_ptr())
}

fn epoch() -> Date {
    Date::from_ymd(1970, 1, 1).unwrap()
}

/// The location of every row of every chunk, or the code and path of the
/// error, as they stand in the errors JSON.
fn expect(cal: &FiscalCalendar, source: &Source) -> Result<Vec<Vec<Option<Location>>>, String> {
    let error = |code: &str, path: &str| format!(r#""code":"{code}","path":"{path}""#);
    let refused = || error("INVALID_ARGUMENT", "dates");
    let fails = |call| source.stream && source.fails_at == Some(call);
    if fails(0) || source.dictionary {
        return Err(refused());
    }
    match source.format.as_ref().map(|f| f.as_bytes()) {
        Some(b"tdD") => {}
        Some(f) if f.starts_with(b"ts") => return Err(error("TIMESTAMP_REJECTED", "dates")),
        _ => return Err(refused()),
    }
    let count = if source.stream {
        source.chunks.len()
    } else {
        1
    };
    let (mut chunks, mut first) = (Vec::new(), 0);
    for (i, chunk) in source.chunks.iter().take(count).enumerate() {
        if fails(i + 1) {
            return Err(refused());
        }
        let rows = chunk.rows().ok_or_else(refused)?;
        let mut located = Vec::new();
        for row in rows {
            if chunk.valid.as_ref().is_some_and(|valid| !valid[row]) {
                located.push(None);
                continue;
            }
            let path = format!("dates[{}]", first + located.len());
            let date = epoch()
                .checked_add_days(chunk.days[row].into())
                .ok_or_else(|| error("OUT_OF_RANGE", &path))?;
            let location = cal
                .locate(date)
                .map_err(|e| error(e.code.as_str(), &path))?;
            located.push(Some(location));
        }
        first += located.len();
        chunks.push(located);
    }
    if fails(count + 1) {
        return Err(refused());
    }
    Ok(chunks)
}

/// The value of some of the columns; the Python tests compare all of them.
fn value(name: &CStr, at: &Location) -> Option<Option<i32>> {
    let int = |v: Option<u32>| v.map(|v| v as i32);
    Some(match name.to_bytes() {
        b"date" => Some(epoch().days_until(at.date)),
        b"fiscal_year" => Some(at.year.year),
        b"week" => int(at.week.index),
        b"day_of_year" => int(Some(at.day_of_year)),
        b"period_end_exclusive" => Some(epoch().days_until(at.period.end_exclusive)),
        b"week_is_extra_week" => Some(i32::from(at.week.has_extra_week)),
        b"year_weeks" => int(at.year.weeks),
        _ => return None,
    })
}

/// Reads one exported column in full.
///
/// # Safety
///
/// `array` is a column that `arrow` exported with the format `format`.
unsafe fn read(array: &ArrowArray, format: &CStr) -> Vec<Option<i32>> {
    // SAFETY: the caller's promise; every column has two buffers, not NULL.
    unsafe {
        let [valid, values] = *array.buffers.cast::<[*const u8; 2]>();
        let bit = |bits: *const u8, i: usize| (*bits.add(i / 8) >> (i % 8)) & 1 == 1;
        (0..array.length as usize)
            .map(|i| {
                bit(valid, i).then(|| {
                    if format == c"b" {
                        i32::from(bit(values, i))
                    } else {
                        *values.cast::<i32>().add(i)
                    }
                })
            })
            .collect()
    }
}

/// Reads the table as a consumer does and compares it with `want`.
fn compare(table: Table, want: &[Vec<Option<Location>>]) {
    drop(table.stream()); // Exported and never read.
    let mut stream = table.stream();
    drop(table);
    let mut schema = ArrowSchema::released();
    // SAFETY: the stream is not released, and the callbacks get structs to overwrite.
    let next = |stream: &mut ArrowArrayStream| unsafe {
        let mut array = ArrowArray::released();
        assert_eq!(stream.get_next.unwrap()(stream, &mut array), 0);
        (!array.is_released()).then_some(array)
    };
    // SAFETY: as above; a schema of ours has valid children, formats and names.
    let columns: Vec<(&CStr, &CStr)> = unsafe {
        assert_eq!(stream.get_schema.unwrap()(&mut stream, &mut schema), 0);
        assert_eq!(CStr::from_ptr(schema.format), c"+s");
        slice::from_raw_parts(schema.children, schema.n_children as usize)
            .iter()
            .map(|&c| (CStr::from_ptr((*c).name), CStr::from_ptr((*c).format)))
            .collect()
    };
    for rows in want {
        let batch = next(&mut stream).expect("one batch per chunk");
        assert_eq!(batch.length, rows.len() as i64);
        assert_eq!(batch.n_children, columns.len() as i64);
        // Every column but the last is moved out and outlives the batch.
        // SAFETY: a batch of ours has valid children, and nothing else uses them.
        let arrays: Vec<ArrowArray> = unsafe {
            slice::from_raw_parts(batch.children, columns.len() - 1)
                .iter()
                .map(|&c| take(c).expect("a column"))
                .collect()
        };
        drop(batch);
        for ((name, format), array) in columns.iter().zip(&arrays) {
            assert_eq!(array.length, rows.len() as i64);
            // SAFETY: the array and the format are of the same column of ours.
            let got = unsafe { read(array, format) };
            assert_eq!(
                array.null_count,
                got.iter().filter(|v| v.is_none()).count() as i64
            );
            for (at, got) in rows.iter().zip(got) {
                match at {
                    None => assert_eq!(got, None, "{name:?}"),
                    Some(at) => assert_eq!(value(name, at).unwrap_or(got), got, "{name:?}"),
                }
            }
        }
    }
    for _ in 0..2 {
        assert!(next(&mut stream).is_none(), "more batches than chunks");
    }
}

/// Locates `source` and panics unless the result is the per-value API's, or the
/// expected error, and every input struct was released. Returns the errors JSON.
pub fn check(cal: &FiscalCalendar, source: &Source) -> Result<(), String> {
    let live = Live::default();
    let got = source.export(&live).locate(cal);
    assert_eq!(live.get(), 0, "input structs that are not released");
    match (expect(cal, source), got) {
        (Ok(want), Ok(table)) => {
            compare(table, &want);
            Ok(())
        }
        (Err(want), Err(json)) => {
            assert!(json.contains(&want), "want {want}, got {json}");
            Err(json)
        }
        (want, got) => panic!("want {want:?}, got {:?}", got.err()),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 29 Jan 2023, 3 Feb 2024 (in a 53rd week) and 1 Jan 1970.
    const DAYS: [i32; 3] = [19_386, 19_756, 0];

    fn located(source: &Source) -> Result<(), String> {
        let definition = include_str!("../../../docs/examples/retail-4-5-4.json");
        check(&FiscalCalendar::from_json(definition).unwrap(), source)
    }

    /// The error for a chunk after a good one, in a stream, and for it alone.
    fn refused(chunk: Chunk) {
        let mut source = Source::new(vec![Chunk::new(&DAYS), chunk]);
        assert!(located(&source).is_err());
        source.chunks.remove(0);
        source.stream = false;
        assert!(located(&source).is_err());
    }

    #[test]
    fn slices_nulls_and_empty_chunks() {
        let mut sliced = Chunk::new(&[&DAYS[..]; 4].concat());
        sliced.valid = Some((0..12).map(|i| i % 3 != 1).collect());
        for (offset, length, null_count) in [(0, 12, 4), (1, 9, -1), (7, 5, 2), (9, 0, i64::MIN)] {
            sliced.offset = offset;
            sliced.length = length;
            sliced.null_count = null_count;
            let chunks = vec![Chunk::new(&[]), sliced.clone(), Chunk::new(&DAYS)];
            located(&Source::new(chunks)).unwrap();
            let mut array = Source::new(vec![sliced.clone()]);
            array.stream = false;
            located(&array).unwrap();
        }
        located(&Source::new(Vec::new())).unwrap();
    }

    #[test]
    fn a_date_that_fails_after_a_good_chunk() {
        let source = Source::new(vec![Chunk::new(&DAYS), Chunk::new(&[0, i32::MAX])]);
        assert!(located(&source).unwrap_err().contains("dates[4]"));
    }

    #[test]
    fn structs_that_break_a_rule() {
        let good = Chunk::new(&DAYS);
        refused(Chunk {
            length: -1,
            ..good.clone()
        });
        refused(Chunk {
            offset: i64::MIN,
            ..good.clone()
        });
        refused(Chunk {
            n_buffers: 3,
            ..good.clone()
        });
        refused(Chunk {
            no_buffers: true,
            ..good.clone()
        });
        refused(Chunk {
            no_values: true,
            ..good
        });
    }

    #[test]
    fn nulls_without_a_validity_bitmap() {
        refused(Chunk {
            null_count: 1,
            ..Chunk::new(&DAYS)
        });
    }

    #[test]
    fn a_length_that_no_buffer_can_have() {
        refused(Chunk {
            length: i64::MAX,
            ..Chunk::new(&DAYS)
        });
        refused(Chunk {
            offset: i64::MAX,
            ..Chunk::new(&DAYS)
        });
    }

    #[test]
    fn a_stream_that_fails_at_any_call() {
        let mut source = Source::new(vec![Chunk::new(&DAYS), Chunk::new(&DAYS)]);
        for call in 0..4 {
            source.fails_at = Some(call);
            source.message = None;
            assert!(located(&source).unwrap_err().contains("error 5"));
            source.message = Some(c"the disk is full".into());
            assert!(located(&source).unwrap_err().contains("the disk is full"));
        }
    }

    #[test]
    fn other_types() {
        let mut source = Source::new(vec![Chunk::new(&DAYS)]);
        for format in [
            Some(c"tdm"),
            Some(c"tsu:UTC"),
            Some(c""),
            Some(c"\xff"),
            None,
        ] {
            source.format = format.map(CString::from);
            located(&source).unwrap_err();
        }
        source.format = Some(c"tdD".into());
        source.dictionary = true;
        located(&source).unwrap_err();
    }

    #[test]
    fn a_struct_is_taken_once() {
        let live = Live::default();
        let mut array = export_array(&Chunk::new(&DAYS), &live);
        // SAFETY: the array is initialised and used by nothing else.
        let (first, second) = unsafe { (take(&mut array), take(&mut array)) };
        assert!(first.is_some() && second.is_none());
        drop((first, array));
        assert_eq!(live.get(), 0);
    }
}
