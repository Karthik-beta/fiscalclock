// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! The Python binding's reading and writing of Arrow C data (ADR-0057), given
//! columns that are sliced, chunked, of other types, failing or malformed.
//! `check` compares each result with the per-value API.
#![no_main]

use std::ffi::CString;

use fiscalclock::FiscalCalendar;
use fiscalclock_fuzz::arrow_producer::{Chunk, Source, check};
use libfuzzer_sys::arbitrary::{Result, Unstructured};
use libfuzzer_sys::fuzz_target;

fn text(u: &mut Unstructured) -> Result<Option<CString>> {
    let bytes: Option<Vec<u8>> = u.arbitrary()?;
    Ok(bytes.map(|b| CString::new(b.split(|&c| c == 0).next().unwrap_or_default()).unwrap()))
}

fn chunk(u: &mut Unstructured) -> Result<Chunk> {
    let count = u.int_in_range(0..=40usize)?;
    let mut days = Vec::new();
    for _ in 0..count {
        days.push(if u.ratio(31u8, 32)? {
            u.int_in_range(-20_000..=40_000)? // The years 1915 to 2079.
        } else {
            u.arbitrary()?
        });
    }
    let mut chunk = Chunk::new(&days);
    let offset = u.int_in_range(0..=count)?;
    chunk.offset = offset as i64;
    chunk.length = u.int_in_range(0..=count - offset)? as i64;
    if u.arbitrary()? {
        chunk.valid = Some(
            (0..count)
                .map(|_| u.arbitrary())
                .collect::<Result<Vec<bool>>>()?,
        );
    }
    if u.ratio(1u8, 4)? {
        chunk.null_count = u.arbitrary()?;
    }
    if u.ratio(1u8, 8)? {
        // More values than a buffer can hold, so not a lie about a real one.
        let huge = i64::MAX / 4 + 1..=i64::MAX;
        match u.int_in_range(0..=6u8)? {
            0 => chunk.length = u.int_in_range(i64::MIN..=-1)?,
            1 => chunk.offset = u.int_in_range(i64::MIN..=-1)?,
            2 => chunk.length = u.int_in_range(huge)?,
            3 => chunk.offset = u.int_in_range(huge)?,
            4 => chunk.n_buffers = *u.choose(&[i64::MIN, -1, 0, 1, 3])?,
            5 => chunk.no_buffers = true,
            _ => chunk.no_values = true,
        }
    }
    Ok(chunk)
}

fn source(u: &mut Unstructured) -> Result<Source> {
    let stream = u.ratio(3u8, 4)?;
    let count = u.int_in_range(usize::from(!stream)..=4)?;
    let mut source = Source::new((0..count).map(|_| chunk(u)).collect::<Result<Vec<_>>>()?);
    source.stream = stream;
    if u.ratio(1u8, 8)? {
        source.fails_at = Some(u.int_in_range(0..=5)?);
        source.message = text(u)?;
    }
    if u.ratio(1u8, 16)? {
        source.format = match u.int_in_range(0..=2u8)? {
            0 => Some(c"tsu:UTC".into()),
            1 => Some(c"tdm".into()),
            _ => text(u)?,
        };
    }
    source.dictionary = u.ratio(1u8, 32)?;
    Ok(source)
}

// Reading the vectors takes seconds in an instrumented build; outside the timed run.
fuzz_target!(init: { fiscalclock_fuzz::definitions(); }, |data: &[u8]| {
    let mut u = Unstructured::new(data);
    let defs = fiscalclock_fuzz::definitions();
    let def = &defs[u.choose_index(defs.len()).unwrap_or(0)];
    let (Ok(cal), Ok(source)) = (FiscalCalendar::from_json(&def.to_string()), source(&mut u)) else {
        return;
    };
    if let Err(errors) = check(&cal, &source) {
        fiscalclock_fuzz::check(&errors);
    }
});
