# Command-line interface

The `fiscalclock` command runs the operations of the [JSON API](../spec/api-v1.md) on a calendar definition and prints their JSON. It can also export the date dimension as CSV, Parquet or SQL `INSERT` statements, so that a calendar table can be made without writing code. [ADR-0044](https://github.com/Karthik-beta/fiscalclock/wiki/ADR-0044-command-line-interface-and-export-formats) records the design.

The examples on this page read [`docs/examples/retail-4-5-4.json`](examples/retail-4-5-4.json), an illustrative definition ([`docs/examples/README.md`](examples/README.md)), and run from the repository root. `cli/tests/docs.rs` runs every command on this page and checks that it prints the output shown.

## Install

With Rust 1.85 or later:

```sh
cargo install fiscalclock-cli --locked
```

From version 0.4.0, each [GitHub release](https://github.com/Karthik-beta/fiscalclock/releases) also carries a binary for Linux x86_64 and arm64 (static, no glibc needed), macOS arm64 and Windows x86_64, named `fiscalclock-cli-<version>-<platform>`, with a CycloneDX SBOM and a build provenance attestation. Check a binary before you run it:

```sh
gh attestation verify fiscalclock-cli-0.5.0-x86_64-unknown-linux-musl --repo Karthik-beta/fiscalclock
```

## Usage

```text
fiscalclock <operation> --definition <file or -> [--args <JSON>]
```

- `<operation>` is one of the operations in the [API spec](../spec/api-v1.md#operations): `validate`, `locate`, `period`, `shift`, `parent`, `children`, `years`, `format`, `parse`, `dimension`, `dimension_csv`, `overlapping`, `to_date`, `trailing`, `check`, `explain` or `describe`.
- `--definition` names the definition file, or `-` to read it from standard input.
- `--args` is the operation's arguments as one JSON object, `{}` when left out.
- `fiscalclock --help` and `fiscalclock <operation> --help` list the options.

The output is the core's JSON, byte for byte the same as the Rust, Python and JavaScript libraries return:

```console
$ fiscalclock locate --definition docs/examples/retail-4-5-4.json --args '{"date":"2024-02-04"}'
{"date":"2024-02-04","year":{"level":"year","year":2024,"index":null,"start":"2024-02-04","end_exclusive":"2025-02-02","last_day":"2025-02-01","days":364,"weeks":52,"has_extra_week":false},"quarter":{"level":"quarter","year":2024,"index":1,"start":"2024-02-04","end_exclusive":"2024-05-05","last_day":"2024-05-04","days":91,"weeks":13,"has_extra_week":false},"period":{"level":"period","year":2024,"index":1,"start":"2024-02-04","end_exclusive":"2024-03-03","last_day":"2024-03-02","days":28,"weeks":4,"has_extra_week":false},"week":{"level":"week","year":2024,"index":1,"start":"2024-02-04","end_exclusive":"2024-02-11","last_day":"2024-02-10","days":7,"weeks":1,"has_extra_week":false},"day_of_year":1,"day_of_quarter":1,"day_of_period":1,"day_of_week":1}
$ fiscalclock period --definition docs/examples/retail-4-5-4.json --args '{"level":"quarter","year":2023,"index":4}'
{"level":"quarter","year":2023,"index":4,"start":"2023-10-29","end_exclusive":"2024-02-04","last_day":"2024-02-03","days":98,"weeks":14,"has_extra_week":true}
$ fiscalclock parse --definition docs/examples/retail-4-5-4.json --args '{"label":"FY2023 W53"}'
{"level":"week","year":2023,"index":53,"start":"2024-01-28","end_exclusive":"2024-02-04","last_day":"2024-02-03","days":7,"weeks":1,"has_extra_week":true}
```

`fiscalclock infer` takes no definition. It prints the definitions that fit known year ends and, optionally, quarter ends ([`infer`](../spec/api-v1.md#infer)), with the fields that those dates cannot decide in `undetermined`:

```console
$ fiscalclock infer --args '{"year_ends":["2023-01-28","2024-02-03"]}'
{"candidates":[{"definition":{"naming":{"default":"fy","schemes":{"fy":{"century_pivot":null,"offset":0,"templates":{"year":"FY{yyyy}"},"year_number":"end"}}},"spec_version":1,"subdivision":{"extra_week":{"period":12},"periods":[4,4,5,4,4,5,4,4,5,4,4,5],"quarters":[3,3,3,3],"type":"week_pattern"},"week":{"numbering":"contains_start","starts_on":"sunday"},"year":{"anchor":{"day":"last","edge":"end","month":1,"rule":"nearest"},"type":"week_based"}},"undetermined":["naming","subdivision"],"diverges":null}]}
```

The command reads only the files named on its command line. It reads no environment variable and no clock, and makes no network call.

## Exit codes

| Code | Meaning | Output |
| --- | --- | --- |
| 0 | Success. | The result, on standard output. |
| 1 | The operation returned errors, for example an invalid definition or argument. | `{"errors":[…]}`, on standard output, so a script reads one stream. |
| 2 | The command line is wrong, or a file cannot be read or the output written. | A message on standard error. |

```console
$ fiscalclock locate --definition docs/examples/retail-4-5-4.json --args '{"date":"2024-02-30"}'
{"errors":[{"code":"INVALID_DATE","path":"date","message":"\"2024-02-30\" is not a YYYY-MM-DD civil date in the years 0001-9999","hint":"pass a plain date such as \"2024-02-03\", without a time or zone","details":null}]}
```

The command above exits with 1, because 30 February is not a date.

## Check a dataset

`check` compares the periods in a dataset with the calendar ([`check`](../spec/api-v1.md#check)). It is a proposal (ADR-0056) and not in a release. Instead of `--args` it can read a CSV file:

- `--csv` names the file, or `-` for standard input. Its first line is a header with the columns `start`, `end`, and `label` or `level`, `year` and `index`. Other columns are ignored, an empty cell counts as missing, and dates are `YYYY-MM-DD`.
- `--ends` is required with `--csv`: `inclusive` when `end` is a period's last day, or `exclusive` when it is the day after it.

The dataset [`reported-periods.csv`](examples/reported-periods.csv) is illustrative. Its first row matches, its second leaves out the 53rd week, and its third has a label that the definition does not use:

```console
$ fiscalclock check --definition docs/examples/retail-4-5-4.json --csv docs/examples/reported-periods.csv --ends inclusive
{"rows":[{"status":"match","period":{"level":"quarter","year":2023,"index":3,"start":"2023-07-30","end_exclusive":"2023-10-29","last_day":"2023-10-28","days":91,"weeks":13,"has_extra_week":false},"code":null,"candidates":[]},{"status":"mismatch","period":{"level":"quarter","year":2023,"index":4,"start":"2023-10-29","end_exclusive":"2024-02-04","last_day":"2024-02-03","days":98,"weeks":14,"has_extra_week":true},"code":null,"candidates":[]},{"status":"unknown","period":null,"code":"LABEL_NOT_RECOGNISED","candidates":[]}],"counts":{"match":1,"mismatch":1,"unknown":1,"ambiguous":0}}
```

The exit code is 0 when every row could be read, whatever the counts say. Read `counts` to find out whether every row matches. A cell that cannot be used, such as a date in another format, gives exit code 1 and an error whose path counts the rows from 0 below the header: `rows[0]` is the first. Blank lines are not counted.

## Export the date dimension

`dimension` takes the range as `--start` and `--end-exclusive`, a half-open interval of at most 146,097 days, instead of `--args`. `--format` chooses the output:

| `--format` | Output |
| --- | --- |
| `json` (default) | The rows as JSON, as the `dimension` operation returns them. |
| `csv` | The CSV text of `dimension_csv`, byte for byte: a header row, `\n` line endings and a final newline. |
| `parquet` | A Parquet file with one row group (none for an empty range), uncompressed, in the same column order. Dates are `DATE`, integers `INT32`, booleans `BOOLEAN`, and labels nullable UTF-8 strings. |
| `sql` | One `INSERT INTO … VALUES` statement per row, for the table that `--table` names (`fiscal_calendar` by default). `--create-table` starts with a `CREATE TABLE` statement. |

The [date dimension guide](https://fiscalclock.karthik.nz/guides/date-dimension/) describes the columns.

```console
$ fiscalclock dimension --definition docs/examples/retail-4-5-4.json --start 2024-02-03 --end-exclusive 2024-02-05 --format csv
date,calendar_id,fiscal_year,quarter,period,week,day_of_year,day_of_quarter,day_of_period,day_of_week,year_start,year_last_day,quarter_start,quarter_last_day,period_start,period_last_day,week_start,week_last_day,year_has_extra_week,period_has_extra_week,week_is_extra_week,period_of_quarter,week_of_quarter,week_of_period,year_seq,quarter_seq,period_seq,week_seq,days_in_year,days_in_quarter,days_in_period,weeks_in_year,label_nrf_year,label_nrf_quarter,label_nrf_period,label_nrf_week
2024-02-03,efc8868a4b19eaab,2023,4,12,53,371,98,35,7,2023-01-29,2024-02-03,2023-10-29,2024-02-03,2023-12-31,2024-02-03,2024-01-28,2024-02-03,true,true,true,3,14,5,2023,8092,24276,105555,371,98,35,53,FY2023,FY2023 Q4,FY2023 P12,FY2023 W53
2024-02-04,efc8868a4b19eaab,2024,1,1,1,1,1,1,1,2024-02-04,2025-02-01,2024-02-04,2024-05-04,2024-02-04,2024-03-02,2024-02-04,2024-02-10,false,false,false,1,1,1,2024,8093,24277,105556,364,91,28,52,FY2024,FY2024 Q1,FY2024 P01,FY2024 W01
```

Redirect binary output to a file: `fiscalclock dimension … --format parquet > days.parquet`. The shell empties that file before the command runs, and an operation error is then written to it as JSON. To keep the last good export, write to a new file and replace the old one only when the exit code is 0.

### SQL

The SQL output uses only `CREATE TABLE` and `INSERT INTO … VALUES`, with the types `DATE`, `INTEGER`, `BOOLEAN` and `VARCHAR`, and names no database product. The table and column names are quoted with `"`, so a keyword such as `select` works as a table name. Text is quoted with `'`, and a `'` inside a label is doubled. Booleans are `TRUE` and `FALSE`, and a label that cannot be formatted is `NULL`. SQL text cannot hold a NUL character, so a label containing one stops the SQL export with exit 2. A label containing a backslash `\` stops it too, because some databases read a backslash in a string as an escape character, so the same text would load differently in different databases. Use `--format csv`, `json` or `parquet` for such labels.

Dates are written as plain strings such as `'2024-02-04'`, which a `DATE` column converts on insert. SQLite does not accept the typed literal `DATE '2024-02-04'`, which `cli/tests/load_check.py` checks. Each pull request loads the output into SQLite and DuckDB and compares the loaded rows with the JSON rows.

```console
$ fiscalclock dimension --definition docs/examples/retail-4-5-4.json --start 2024-02-04 --end-exclusive 2024-02-05 --format sql --table retail_days --create-table
CREATE TABLE "retail_days" (
  "date" DATE,
  "calendar_id" VARCHAR,
  "fiscal_year" INTEGER,
  "quarter" INTEGER,
  "period" INTEGER,
  "week" INTEGER,
  "day_of_year" INTEGER,
  "day_of_quarter" INTEGER,
  "day_of_period" INTEGER,
  "day_of_week" INTEGER,
  "year_start" DATE,
  "year_last_day" DATE,
  "quarter_start" DATE,
  "quarter_last_day" DATE,
  "period_start" DATE,
  "period_last_day" DATE,
  "week_start" DATE,
  "week_last_day" DATE,
  "year_has_extra_week" BOOLEAN,
  "period_has_extra_week" BOOLEAN,
  "week_is_extra_week" BOOLEAN,
  "period_of_quarter" INTEGER,
  "week_of_quarter" INTEGER,
  "week_of_period" INTEGER,
  "year_seq" INTEGER,
  "quarter_seq" INTEGER,
  "period_seq" INTEGER,
  "week_seq" INTEGER,
  "days_in_year" INTEGER,
  "days_in_quarter" INTEGER,
  "days_in_period" INTEGER,
  "weeks_in_year" INTEGER,
  "label_nrf_year" VARCHAR,
  "label_nrf_quarter" VARCHAR,
  "label_nrf_period" VARCHAR,
  "label_nrf_week" VARCHAR
);
INSERT INTO "retail_days" ("date", "calendar_id", "fiscal_year", "quarter", "period", "week", "day_of_year", "day_of_quarter", "day_of_period", "day_of_week", "year_start", "year_last_day", "quarter_start", "quarter_last_day", "period_start", "period_last_day", "week_start", "week_last_day", "year_has_extra_week", "period_has_extra_week", "week_is_extra_week", "period_of_quarter", "week_of_quarter", "week_of_period", "year_seq", "quarter_seq", "period_seq", "week_seq", "days_in_year", "days_in_quarter", "days_in_period", "weeks_in_year", "label_nrf_year", "label_nrf_quarter", "label_nrf_period", "label_nrf_week") VALUES ('2024-02-04', 'efc8868a4b19eaab', 2024, 1, 1, 1, 1, 1, 1, 1, '2024-02-04', '2025-02-01', '2024-02-04', '2024-05-04', '2024-02-04', '2024-03-02', '2024-02-04', '2024-02-10', FALSE, FALSE, FALSE, 1, 1, 1, 2024, 8093, 24277, 105556, 364, 91, 28, 52, 'FY2024', 'FY2024 Q1', 'FY2024 P01', 'FY2024 W01');
```

The table name must match `[A-Za-z_][A-Za-z0-9_]*`:

```console
$ fiscalclock dimension --definition docs/examples/retail-4-5-4.json --start 2024-02-04 --end-exclusive 2024-02-05 --format sql --table retail-days
error: --table "retail-days" must match [A-Za-z_][A-Za-z0-9_]*
```
