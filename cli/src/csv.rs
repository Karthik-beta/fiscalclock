// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! The rows of `check` from CSV text (ADR-0056, proposed). It only converts:
//! the core reports a missing or unusable value at `rows[i]`, where row 0 is
//! the first record below the header.

use serde_json::{Map, Value};

/// The columns `check` reads; the others are ignored.
const COLUMNS: [&str; 6] = ["label", "level", "year", "index", "start", "end"];

/// The records below the header as the `rows` argument. An empty cell is left out.
pub(crate) fn rows(text: &str) -> Result<Vec<Value>, String> {
    // Spreadsheets start UTF-8 CSV files with a byte order mark.
    let mut records = records(text.strip_prefix('\u{feff}').unwrap_or(text))?.into_iter();
    let header = records.next().ok_or("the CSV has no header row")?;
    for column in COLUMNS {
        if header.iter().filter(|h| *h == column).count() > 1 {
            return Err(format!("the CSV has two columns named {column}"));
        }
    }
    records
        .enumerate()
        .map(|(i, record)| {
            if record.len() != header.len() {
                return Err(format!(
                    "row {i} below the header has {} cells, and the header has {}",
                    record.len(),
                    header.len()
                ));
            }
            let mut row = Map::new();
            for (name, cell) in header.iter().zip(record) {
                if cell.is_empty() || !COLUMNS.contains(&name.as_str()) {
                    continue;
                }
                let value = match cell.parse::<i64>() {
                    Ok(n) if name == "year" || name == "index" => Value::from(n),
                    _ => Value::from(cell),
                };
                row.insert(name.clone(), value);
            }
            Ok(Value::Object(row))
        })
        .collect()
}

/// RFC 4180 records, with `\n`, `\r\n` or `\r` line endings. Blank lines are skipped.
fn records(text: &str) -> Result<Vec<Vec<String>>, String> {
    let mut out = Vec::new();
    let mut record = Vec::new();
    let mut chars = text.chars().peekable();
    while chars.peek().is_some() || !record.is_empty() {
        let mut cell = String::new();
        let quoted = chars.next_if_eq(&'"').is_some();
        if quoted {
            loop {
                match chars.next() {
                    Some('"') if chars.next_if_eq(&'"').is_some() => cell.push('"'),
                    Some('"') => break,
                    Some(c) => cell.push(c),
                    None => return Err(String::from("a quoted CSV cell is not closed")),
                }
            }
        } else {
            while let Some(c) = chars.next_if(|c| !matches!(c, ',' | '\n' | '\r')) {
                cell.push(c);
            }
        }
        let blank = record.is_empty() && cell.is_empty() && !quoted;
        record.push(cell);
        match chars.next() {
            Some(',') => continue,
            Some('\r') => {
                chars.next_if_eq(&'\n');
            }
            Some('\n') | None => {}
            Some(c) => return Err(format!("{c:?} follows a quoted CSV cell")),
        }
        let record = std::mem::take(&mut record);
        if !blank {
            out.push(record);
        }
    }
    Ok(out)
}

#[cfg(test)]
mod tests {
    use serde_json::json;

    use super::*;

    #[test]
    fn records_follow_rfc_4180() {
        let parsed = |text| records(text).unwrap();
        assert_eq!(parsed("a,b\n1,2\n"), [["a", "b"], ["1", "2"]]);
        assert_eq!(parsed("a,b\r\n1,2"), [["a", "b"], ["1", "2"]]);
        assert_eq!(parsed("a,b\r1,\r"), [["a", "b"], ["1", ""]]);
        assert_eq!(parsed("\n\na,\n\n,\n"), [["a", ""], ["", ""]]);
        assert_eq!(parsed("a,"), [["a", ""]]);
        assert_eq!(parsed("\"x, \"\"y\"\"\nz\",5\""), [["x, \"y\"\nz", "5\""]]);
        assert_eq!(parsed("\"\"\n"), [[""]]);
        assert!(parsed("").is_empty());
        assert!(records("\"a").unwrap_err().contains("not closed"));
        assert!(records("\"a\"b").unwrap_err().contains("'b' follows"));
    }

    #[test]
    fn cells_become_the_arguments_of_check() {
        let text = "\u{feff}end,label,level,year,index,start,revenue\n\
                    b,2023,,,,a,1\n\
                    d,,quarter,2023,x,c,\n";
        assert_eq!(
            rows(text).unwrap(),
            [
                json!({"label": "2023", "start": "a", "end": "b"}),
                json!({"level": "quarter", "year": 2023, "index": "x", "start": "c", "end": "d"}),
            ]
        );
        assert_eq!(rows("start,end\n").unwrap(), Vec::<Value>::new());
        assert!(rows("").unwrap_err().contains("no header"));
        assert!(rows("start,x,x\n1,2\n").unwrap_err().contains("2 cells"));
        assert!(rows("end,end\n").unwrap_err().contains("named end"));
    }
}
