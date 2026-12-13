// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! The `fiscalclock` command (ADR-0044): one subcommand per operation of the
//! core's JSON API, whose JSON it prints unchanged, and `dimension` exports in
//! CSV, Parquet and SQL.
//!
//! [`run`] does all the work and touches nothing outside its arguments, so the
//! tests and the fuzz target call it without a process or a file.

use std::ffi::OsString;
use std::sync::Arc;

use clap::{Arg, ArgAction, ArgMatches, Command};
use fiscalclock::{Date, FIXED_COLUMNS, FiscalCalendar, json};
use serde_json::{Map, Value};

/// The operations of `spec/api-v1.md`, in its order.
pub const OPERATIONS: [&str; 15] = [
    "validate",
    "locate",
    "period",
    "shift",
    "parent",
    "children",
    "years",
    "format",
    "parse",
    "dimension",
    "dimension_csv",
    "overlapping",
    "to_date",
    "trailing",
    "explain",
];

/// What the command writes and the exit code it returns.
#[derive(Debug, PartialEq, Eq)]
pub struct Output {
    /// 0 on success, 1 when the operation returned errors (their JSON is on
    /// stdout), 2 when the command line is wrong or the command cannot run.
    pub code: u8,
    pub stdout: Vec<u8>,
    pub stderr: String,
}

impl Output {
    fn usage(message: impl Into<String>) -> Output {
        Output {
            code: 2,
            stdout: Vec::new(),
            stderr: message.into(),
        }
    }
}

fn command() -> Command {
    let definition = Arg::new("definition")
        .long("definition")
        .value_name("FILE")
        .required(true)
        .help("The calendar definition: a JSON file, or - for standard input");
    let args = Arg::new("args")
        .long("args")
        .value_name("JSON")
        .help("The operation's arguments as a JSON object [default: {}]");
    let operation = |name: &'static str| {
        Command::new(name)
            .about(format!("Runs `{name}` and prints its JSON"))
            .arg(definition.clone())
            .arg(args.clone())
    };
    let dimension = operation("dimension")
        .about("One row per day, as JSON, CSV, Parquet or SQL INSERT statements")
        .arg(
            Arg::new("start")
                .long("start")
                .value_name("DATE")
                .help("First day, YYYY-MM-DD")
                .conflicts_with("args"),
        )
        .arg(
            Arg::new("end_exclusive")
                .long("end-exclusive")
                .value_name("DATE")
                .help("Day after the last day, YYYY-MM-DD")
                .conflicts_with("args"),
        )
        .arg(
            Arg::new("format")
                .long("format")
                .value_parser(["json", "csv", "parquet", "sql"])
                .default_value("json")
                .help("Output format"),
        )
        .arg(
            Arg::new("table")
                .long("table")
                .value_name("NAME")
                .default_value("fiscal_calendar")
                .help("Table name for --format sql, matching [A-Za-z_][A-Za-z0-9_]*"),
        )
        .arg(
            Arg::new("create_table")
                .long("create-table")
                .action(ArgAction::SetTrue)
                .help("With --format sql, start with a CREATE TABLE statement"),
        );
    Command::new("fiscalclock")
        // The same usage text whatever the program file is called.
        .bin_name("fiscalclock")
        .version(env!("CARGO_PKG_VERSION"))
        .about("Fiscal calendar engine: runs an operation on a JSON calendar definition")
        .subcommand_required(true)
        .subcommands(OPERATIONS.iter().map(|&name| {
            if name == "dimension" {
                dimension.clone()
            } else {
                operation(name)
            }
        }))
}

/// Runs the command line `args` (the program name first). `read` returns the
/// bytes of a file named on the command line, or of standard input for `-`.
pub fn run<I, T>(args: I, read: &mut dyn FnMut(&str) -> std::io::Result<Vec<u8>>) -> Output
where
    I: IntoIterator<Item = T>,
    T: Into<OsString> + Clone,
{
    let matches = match command().try_get_matches_from(args) {
        Ok(m) => m,
        Err(e) => {
            // --help and --version are successful runs that print to stdout.
            let code = if e.use_stderr() { 2 } else { 0 };
            let text = e.render().to_string();
            return if code == 0 {
                Output {
                    code,
                    stdout: text.into_bytes(),
                    stderr: String::new(),
                }
            } else {
                Output::usage(text)
            };
        }
    };
    let Some((op, m)) = matches.subcommand() else {
        return Output::usage("no operation given");
    };
    let path = m
        .get_one::<String>("definition")
        .map_or("-", String::as_str);
    let definition = match read(path) {
        Ok(bytes) => match String::from_utf8(bytes) {
            Ok(text) => text,
            Err(_) => return Output::usage(format!("error: {path} is not UTF-8 text\n")),
        },
        Err(e) => return Output::usage(format!("error: cannot read {path}: {e}\n")),
    };
    let args = match op_args(m) {
        Ok(a) => a,
        Err(message) => return Output::usage(message),
    };
    if op != "dimension" {
        let out = if op == "validate" {
            json::validate(&definition)
        } else {
            json::call(&definition, op, &args)
        };
        return result(out.into_bytes());
    }
    let format = m.get_one::<String>("format").map_or("json", String::as_str);
    let table = m
        .get_one::<String>("table")
        .map_or("fiscal_calendar", String::as_str);
    if format == "sql" && !valid_table_name(table) {
        return Output::usage(format!(
            "error: --table {table:?} must match [A-Za-z_][A-Za-z0-9_]*\n"
        ));
    }
    let calendar = match FiscalCalendar::from_json(&definition) {
        Ok(c) => c,
        Err(errors) => return result(json::errors_json(errors.as_slice()).into_bytes()),
    };
    if format == "csv" {
        // The core's own CSV, unwrapped from its JSON string.
        let out = calendar.call_json("dimension_csv", &args);
        return match serde_json::from_str::<String>(&out) {
            Ok(csv) => result_ok(csv.into_bytes()),
            Err(_) => result(out.into_bytes()),
        };
    }
    let out = calendar.call_json("dimension", &args);
    if format == "json" || out.starts_with(ERRORS) {
        return result(out.into_bytes());
    }
    let table_out = Table::new(&calendar, &out).and_then(|t| {
        if format == "sql" {
            Ok(t.sql(table, m.get_flag("create_table")).into_bytes())
        } else {
            t.parquet()
        }
    });
    match table_out {
        Ok(bytes) => result_ok(bytes),
        Err(message) => Output::usage(format!("error: {message}\n")),
    }
}

const ERRORS: &str = "{\"errors\":";

fn result(stdout: Vec<u8>) -> Output {
    let code = if stdout.starts_with(ERRORS.as_bytes()) {
        1
    } else {
        0
    };
    Output {
        code,
        stdout,
        stderr: String::new(),
    }
}

fn result_ok(stdout: Vec<u8>) -> Output {
    Output {
        code: 0,
        stdout,
        stderr: String::new(),
    }
}

/// The JSON arguments: `--args`, or for `dimension` the object that
/// `--start` and `--end-exclusive` make.
fn op_args(m: &ArgMatches) -> Result<String, String> {
    if let Some(a) = m.get_one::<String>("args") {
        return Ok(a.clone());
    }
    let date = |id: &str| m.try_get_one::<String>(id).ok().flatten();
    let mut a = Map::new();
    for (id, key) in [("start", "start"), ("end_exclusive", "end_exclusive")] {
        if let Some(d) = date(id) {
            a.insert(key.into(), Value::from(d.as_str()));
        }
    }
    Ok(Value::Object(a).to_string())
}

fn valid_table_name(name: &str) -> bool {
    let mut chars = name.chars();
    chars
        .next()
        .is_some_and(|c| c == '_' || c.is_ascii_alphabetic())
        && chars.all(|c| c == '_' || c.is_ascii_alphanumeric())
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Kind {
    Date,
    Int,
    Bool,
    Text,
    /// A label column: text, or null when the label cannot be formatted.
    Label,
}

/// The type of a fixed column, from its name. [`Table::new`] rejects a value
/// of another type, and the tests export every conformance vector's rows.
fn fixed_kind(name: &str) -> Kind {
    if name == "calendar_id" {
        Kind::Text
    } else if name == "date" || name.ends_with("_start") || name.ends_with("_last_day") {
        Kind::Date
    } else if name.ends_with("extra_week") {
        Kind::Bool
    } else {
        Kind::Int
    }
}

enum Cell {
    Date(Date),
    Int(i32),
    Bool(bool),
    Text(String),
    Null,
}

/// The dimension rows, read back from the core's JSON in column order.
struct Table {
    columns: Vec<(String, Kind)>,
    rows: Vec<Vec<Cell>>,
}

impl Table {
    fn new(calendar: &FiscalCalendar, json: &str) -> Result<Table, String> {
        let columns: Vec<(String, Kind)> = FIXED_COLUMNS
            .iter()
            .map(|c| (String::from(*c), fixed_kind(c)))
            .chain(
                calendar
                    .label_columns()
                    .into_iter()
                    .map(|c| (c, Kind::Label)),
            )
            .collect();
        let parsed: Vec<Map<String, Value>> = serde_json::from_str(json)
            .map_err(|e| format!("cannot read the dimension rows: {e}"))?;
        let rows = parsed
            .iter()
            .map(|row| {
                columns
                    .iter()
                    .map(|(name, kind)| {
                        let value = row.get(name).unwrap_or(&Value::Null);
                        let cell = match (kind, value) {
                            (Kind::Date, Value::String(s)) => Date::parse_iso(s).map(Cell::Date),
                            (Kind::Int, Value::Number(n)) => n
                                .as_i64()
                                .and_then(|n| i32::try_from(n).ok())
                                .map(Cell::Int),
                            (Kind::Bool, Value::Bool(b)) => Some(Cell::Bool(*b)),
                            (Kind::Text | Kind::Label, Value::String(s)) => {
                                Some(Cell::Text(s.clone()))
                            }
                            (Kind::Label, Value::Null) => Some(Cell::Null),
                            _ => None,
                        };
                        cell.ok_or_else(|| {
                            format!("column {name} has the unexpected value {value}")
                        })
                    })
                    .collect::<Result<Vec<Cell>, String>>()
            })
            .collect::<Result<_, _>>()?;
        Ok(Table { columns, rows })
    }

    /// Portable SQL (ADR-0044, Option B). Dates are plain string literals,
    /// which a DATE column converts on insert: SQLite has no `DATE '…'`
    /// literal (`cli/tests/load_check.py` shows this).
    fn sql(&self, table: &str, create: bool) -> String {
        let mut out = String::new();
        let names: Vec<String> = self
            .columns
            .iter()
            .map(|(n, _)| format!("\"{n}\""))
            .collect();
        if create {
            let defs: Vec<String> = self
                .columns
                .iter()
                .zip(&names)
                .map(|((_, kind), name)| {
                    let ty = match kind {
                        Kind::Date => "DATE",
                        Kind::Int => "INTEGER",
                        Kind::Bool => "BOOLEAN",
                        Kind::Text | Kind::Label => "VARCHAR",
                    };
                    format!("  {name} {ty}")
                })
                .collect();
            out.push_str(&format!(
                "CREATE TABLE {table} (\n{}\n);\n",
                defs.join(",\n")
            ));
        }
        for row in &self.rows {
            let values: Vec<String> = row
                .iter()
                .map(|cell| match cell {
                    Cell::Date(d) => format!("'{d}'"),
                    Cell::Int(n) => n.to_string(),
                    Cell::Bool(b) => String::from(if *b { "TRUE" } else { "FALSE" }),
                    Cell::Text(s) => format!("'{}'", s.replace('\'', "''")),
                    Cell::Null => String::from("NULL"),
                })
                .collect();
            out.push_str(&format!(
                "INSERT INTO {table} ({}) VALUES ({});\n",
                names.join(", "),
                values.join(", ")
            ));
        }
        out
    }

    /// One row group, in the column order of `dimension` (ADR-0044).
    fn parquet(&self) -> Result<Vec<u8>, String> {
        use parquet::data_type::{BoolType, ByteArray, ByteArrayType, Int32Type};
        use parquet::file::properties::WriterProperties;
        use parquet::file::writer::SerializedFileWriter;
        use parquet::schema::parser::parse_message_type;

        let fields: Vec<String> = self
            .columns
            .iter()
            .map(|(name, kind)| match kind {
                Kind::Date => format!("REQUIRED INT32 {name} (DATE);"),
                Kind::Int => format!("REQUIRED INT32 {name};"),
                Kind::Bool => format!("REQUIRED BOOLEAN {name};"),
                Kind::Text => format!("REQUIRED BYTE_ARRAY {name} (STRING);"),
                Kind::Label => format!("OPTIONAL BYTE_ARRAY {name} (STRING);"),
            })
            .collect();
        let err = |e: parquet::errors::ParquetError| format!("cannot write Parquet: {e}");
        let schema = Arc::new(
            parse_message_type(&format!("message schema {{ {} }}", fields.join(" ")))
                .map_err(err)?,
        );
        let mut buf = Vec::new();
        let mut writer = SerializedFileWriter::new(
            &mut buf,
            schema,
            Arc::new(WriterProperties::builder().build()),
        )
        .map_err(err)?;
        // Parquet's DATE is days since 1970-01-01.
        let epoch = Date::from_ymd(1970, 1, 1).ok_or("no epoch")?;
        let mut group = writer.next_row_group().map_err(err)?;
        for (i, (_, kind)) in self.columns.iter().enumerate() {
            let Some(mut column) = group.next_column().map_err(err)? else {
                return Err(String::from("cannot write Parquet: too few columns"));
            };
            let cells = self.rows.iter().map(|r| &r[i]);
            match kind {
                Kind::Date | Kind::Int => {
                    let v: Vec<i32> = cells
                        .map(|c| match c {
                            Cell::Date(d) => epoch.days_until(*d),
                            Cell::Int(n) => *n,
                            _ => 0,
                        })
                        .collect();
                    column
                        .typed::<Int32Type>()
                        .write_batch(&v, None, None)
                        .map_err(err)?;
                }
                Kind::Bool => {
                    let v: Vec<bool> = cells.map(|c| matches!(c, Cell::Bool(true))).collect();
                    column
                        .typed::<BoolType>()
                        .write_batch(&v, None, None)
                        .map_err(err)?;
                }
                Kind::Text | Kind::Label => {
                    let mut values = Vec::new();
                    let mut levels = Vec::new();
                    for c in cells {
                        if let Cell::Text(s) = c {
                            values.push(ByteArray::from(s.as_str()));
                            levels.push(1);
                        } else {
                            levels.push(0);
                        }
                    }
                    let def = (*kind == Kind::Label).then_some(levels.as_slice());
                    column
                        .typed::<ByteArrayType>()
                        .write_batch(&values, def, None)
                        .map_err(err)?;
                }
            }
            column.close().map_err(err)?;
        }
        group.close().map_err(err)?;
        writer.close().map_err(err)?;
        Ok(buf)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn table_names() {
        for ok in ["fiscal_calendar", "_t", "T1"] {
            assert!(valid_table_name(ok), "{ok}");
        }
        for bad in ["", "1t", "a-b", "a b", "t;", "é"] {
            assert!(!valid_table_name(bad), "{bad}");
        }
    }

    #[test]
    fn fixed_kinds() {
        assert_eq!(fixed_kind("date"), Kind::Date);
        assert_eq!(fixed_kind("week_last_day"), Kind::Date);
        assert_eq!(fixed_kind("calendar_id"), Kind::Text);
        assert_eq!(fixed_kind("week_is_extra_week"), Kind::Bool);
        assert_eq!(fixed_kind("day_of_week"), Kind::Int);
    }
}
