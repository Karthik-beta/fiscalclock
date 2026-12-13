// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! A Parquet writer for the `dimension` export: one row group, one
//! uncompressed data page (v1) per column, PLAIN encoding, no statistics.
//!
//! Format sources:
//! - Apache Parquet file format and its Thrift definitions:
//!   <https://parquet.apache.org/docs/file-format/> and
//!   <https://github.com/apache/parquet-format/blob/master/src/main/thrift/parquet.thrift>
//! - PLAIN and RLE/bit-packing hybrid encodings:
//!   <https://parquet.apache.org/docs/file-format/data-pages/encodings/>
//! - Thrift compact protocol:
//!   <https://github.com/apache/thrift/blob/master/doc/specs/thrift-compact-protocol.md>
//!
//! `cli/tests/load_check.py` reads the output back with pyarrow and DuckDB.

use fiscalclock::Date;

use crate::{Cell, Kind, Table};

// Thrift compact type ids.
const I32: u8 = 5;
const I64: u8 = 6;
const BINARY: u8 = 8;
const LIST: u8 = 9;
const STRUCT: u8 = 12;

// parquet.thrift enum values.
const BOOLEAN: i32 = 0;
const INT32: i32 = 1;
const BYTE_ARRAY: i32 = 6;
const PLAIN: i32 = 0;
const RLE: i32 = 3;

/// Writes Thrift compact structs. `last` holds the previous field id of each
/// open struct, because field ids are written as deltas from it.
struct Thrift {
    out: Vec<u8>,
    last: Vec<i16>,
}

impl Thrift {
    fn new() -> Thrift {
        Thrift {
            out: Vec::new(),
            last: vec![0],
        }
    }

    fn varint(&mut self, mut v: u64) {
        while v >= 0x80 {
            self.out.push((v as u8) | 0x80);
            v >>= 7;
        }
        self.out.push(v as u8);
    }

    fn zigzag(&mut self, v: i64) {
        self.varint(((v << 1) ^ (v >> 63)) as u64);
    }

    fn header(&mut self, id: i16, ty: u8) {
        let last = self.last.last_mut().expect("an open struct");
        let delta = id - *last;
        *last = id;
        if (1..=15).contains(&delta) {
            self.out.push(((delta as u8) << 4) | ty);
        } else {
            self.out.push(ty);
            self.zigzag(i64::from(id));
        }
    }

    fn i32(&mut self, id: i16, v: i32) {
        self.header(id, I32);
        self.zigzag(i64::from(v));
    }

    fn i64(&mut self, id: i16, v: i64) {
        self.header(id, I64);
        self.zigzag(v);
    }

    fn binary(&mut self, id: i16, b: &[u8]) {
        self.header(id, BINARY);
        self.raw_binary(b);
    }

    fn raw_binary(&mut self, b: &[u8]) {
        self.varint(b.len() as u64);
        self.out.extend_from_slice(b);
    }

    /// Starts a struct field; [`Thrift::end`] closes it.
    fn begin(&mut self, id: i16) {
        self.header(id, STRUCT);
        self.last.push(0);
    }

    /// Starts a struct that is an element of a list.
    fn begin_element(&mut self) {
        self.last.push(0);
    }

    fn end(&mut self) {
        self.out.push(0);
        self.last.pop();
    }

    fn list(&mut self, id: i16, elem: u8, len: usize) {
        self.header(id, LIST);
        if len < 15 {
            self.out.push(((len as u8) << 4) | elem);
        } else {
            self.out.push(0xF0 | elem);
            self.varint(len as u64);
        }
    }
}

impl Table {
    pub(crate) fn parquet(&self) -> Vec<u8> {
        // Parquet's DATE is days since 1970-01-01.
        let epoch = Date::from_ymd(1970, 1, 1).expect("a valid date");
        let mut file = b"PAR1".to_vec();
        let mut chunks = Vec::new();
        // An empty range has no row group, so no pages: a reader sees zero rows.
        let paged = if self.rows.is_empty() {
            0
        } else {
            self.columns.len()
        };
        for (i, (_, kind)) in self.columns.iter().enumerate().take(paged) {
            let cells = self.rows.iter().map(|r| &r[i]);
            let mut data = Vec::new();
            if *kind == Kind::Label {
                // Definition levels, bit width 1, as bit-packed runs of 8.
                let defined: Vec<bool> =
                    cells.clone().map(|c| matches!(c, Cell::Text(_))).collect();
                let groups = defined.len().div_ceil(8);
                let mut levels = Thrift::new();
                levels.varint(((groups as u64) << 1) | 1);
                levels.out.extend(pack_bits(&defined));
                data.extend((levels.out.len() as u32).to_le_bytes());
                data.extend(levels.out);
            }
            match kind {
                Kind::Date | Kind::Int => {
                    for c in cells {
                        let v = match c {
                            Cell::Date(d) => epoch.days_until(*d),
                            Cell::Int(n) => *n,
                            _ => unreachable!("Table::new checks the column types"),
                        };
                        data.extend(v.to_le_bytes());
                    }
                }
                Kind::Bool => {
                    let bits: Vec<bool> = cells.map(|c| matches!(c, Cell::Bool(true))).collect();
                    data.extend(pack_bits(&bits));
                }
                Kind::Text | Kind::Label => {
                    for c in cells {
                        if let Cell::Text(s) = c {
                            data.extend((s.len() as u32).to_le_bytes());
                            data.extend(s.as_bytes());
                        }
                    }
                }
            }
            let mut page = Thrift::new();
            page.i32(1, 0); // DATA_PAGE
            page.i32(2, data.len() as i32);
            page.i32(3, data.len() as i32);
            page.begin(5);
            page.i32(1, self.rows.len() as i32);
            page.i32(2, PLAIN);
            page.i32(3, RLE);
            page.i32(4, RLE);
            page.end();
            page.out.push(0);
            let offset = file.len() as i64;
            let size = (page.out.len() + data.len()) as i64;
            file.extend(page.out);
            file.extend(data);
            chunks.push((offset, size));
        }

        let mut meta = Thrift::new();
        meta.i32(1, 1); // version
        meta.list(2, STRUCT, self.columns.len() + 1);
        meta.begin_element();
        meta.binary(4, b"schema");
        meta.i32(5, self.columns.len() as i32);
        meta.end();
        for (name, kind) in &self.columns {
            meta.begin_element();
            meta.i32(1, physical(*kind));
            meta.i32(3, i32::from(*kind == Kind::Label)); // REQUIRED or OPTIONAL
            meta.binary(4, name.as_bytes());
            // converted_type for older readers, logicalType for newer ones.
            let logical = match kind {
                Kind::Date => Some((6, 6)),
                Kind::Text | Kind::Label => Some((0, 1)),
                Kind::Int | Kind::Bool => None,
            };
            if let Some((converted, union_field)) = logical {
                meta.i32(6, converted);
                meta.begin(10);
                meta.begin(union_field);
                meta.end();
                meta.end();
            }
            meta.end();
        }
        let rows = self.rows.len() as i64;
        meta.i64(3, rows);
        meta.list(4, STRUCT, usize::from(rows > 0));
        if rows > 0 {
            meta.begin_element();
            meta.list(1, STRUCT, self.columns.len());
            for ((name, kind), (offset, size)) in self.columns.iter().zip(&chunks) {
                meta.begin_element();
                meta.i64(2, *offset);
                meta.begin(3);
                meta.i32(1, physical(*kind));
                meta.list(2, I32, 2);
                meta.zigzag(i64::from(PLAIN));
                meta.zigzag(i64::from(RLE));
                meta.list(3, BINARY, 1);
                meta.raw_binary(name.as_bytes());
                meta.i32(4, 0); // UNCOMPRESSED
                meta.i64(5, rows);
                meta.i64(6, *size);
                meta.i64(7, *size);
                meta.i64(9, *offset);
                meta.end();
                meta.end();
            }
            meta.i64(2, chunks.iter().map(|(_, s)| s).sum());
            meta.i64(3, rows);
            meta.end();
        }
        meta.out.push(0);
        let len = meta.out.len() as u32;
        file.extend(meta.out);
        file.extend(len.to_le_bytes());
        file.extend(b"PAR1");
        file
    }
}

fn physical(kind: Kind) -> i32 {
    match kind {
        Kind::Date | Kind::Int => INT32,
        Kind::Bool => BOOLEAN,
        Kind::Text | Kind::Label => BYTE_ARRAY,
    }
}

/// Packs bits least significant first, padding the last byte with zeros.
fn pack_bits(bits: &[bool]) -> Vec<u8> {
    bits.chunks(8)
        .map(|c| c.iter().rev().fold(0, |b, &bit| (b << 1) | u8::from(bit)))
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn varints_and_zigzag() {
        let mut t = Thrift::new();
        t.varint(0);
        t.varint(127);
        t.varint(300);
        t.zigzag(0);
        t.zigzag(-1);
        t.zigzag(1);
        t.zigzag(-64);
        t.zigzag(i64::from(i32::MAX));
        assert_eq!(
            t.out,
            [
                0x00, 0x7F, 0xAC, 0x02, 0x00, 0x01, 0x02, 0x7F, 0xFE, 0xFF, 0xFF, 0xFF, 0x0F
            ]
        );
    }

    #[test]
    fn field_deltas() {
        let mut t = Thrift::new();
        t.i32(1, 1); // delta 1
        t.i32(16, 0); // delta 15, the largest short form
        t.i64(40, 2); // delta 24: long form, id 40 zigzag 80
        t.i32(3, -1); // a smaller id: long form
        t.begin(4); // nested struct starts its own deltas
        t.binary(1, b"a");
        t.end();
        t.list(5, I32, 15); // 15 elements: long list header
        t.out.push(0);
        assert_eq!(
            t.out,
            [
                0x15, 0x02, 0xF5, 0x00, 0x06, 0x50, 0x04, 0x05, 0x06, 0x01, 0x1C, 0x18, 0x01, b'a',
                0x00, 0x19, 0xF5, 0x0F, 0x00
            ]
        );
    }

    #[test]
    fn bits() {
        let mut bits = [false; 9];
        bits[0] = true;
        bits[7] = true;
        bits[8] = true;
        assert_eq!(pack_bits(&bits), [0x81, 0x01]);
    }
}
