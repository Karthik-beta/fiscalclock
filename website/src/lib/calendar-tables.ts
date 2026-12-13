// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
/**
 * The date dimension CSV files that the "Calendar tables" page offers for
 * download, one per example definition in docs/examples/, written at build
 * time by the pinned fiscalclock npm package (src/pages/tables/[name].csv.ts).
 *
 * As in landing.ts, fiscalclock's output is only published, never used as an
 * expected value. The build fails unless every row agrees with the year bounds
 * that the independent oracle gives for the same definition, read from
 * conformance/vectors/oracle/docs-example-<name>.json, and dates are
 * contiguous. The website does no calendar arithmetic of its own.
 */
import { FiscalCalendar } from "fiscalclock";
import aprilMarch from "../../../docs/examples/april-march.json";
import fourFourFive from "../../../docs/examples/4-4-5.json";
import retail454 from "../../../docs/examples/retail-4-5-4.json";
import aprilMarchOracle from "../../../conformance/vectors/oracle/docs-example-april-march.json";
import fourFourFiveOracle from "../../../conformance/vectors/oracle/docs-example-4-4-5.json";
import retail454Oracle from "../../../conformance/vectors/oracle/docs-example-retail-4-5-4.json";
import type { VectorFile } from "./examples";

/** The fiscal years every file covers, first and last included. */
export const FIRST_YEAR = 2015;
export const LAST_YEAR = 2035;

const DAY = 86_400_000;
const toDay = (iso: string) => Date.parse(`${iso}T00:00:00Z`) / DAY;
const toIso = (day: number) => new Date(day * DAY).toISOString().slice(0, 10);

/** One fiscal year as the oracle gives it. */
interface OracleYear {
  year: number;
  start: string;
  last_day: string;
  has_extra_week: boolean;
}

interface Source {
  /** File name in docs/examples/, without .json, and in /tables/. */
  name: string;
  definition: Record<string, unknown>;
  /** The oracle's vector for the same definition. */
  oracle: unknown;
}

const SOURCES: Source[] = [
  { name: "april-march", definition: aprilMarch, oracle: aprilMarchOracle },
  { name: "4-4-5", definition: fourFourFive, oracle: fourFourFiveOracle },
  { name: "retail-4-5-4", definition: retail454, oracle: retail454Oracle },
];

/**
 * The oracle's fiscal years FIRST_YEAR to LAST_YEAR, after checking that its
 * vector is for this exact definition. Regenerate the vectors
 * (conformance/generators/generate.py) when an example changes.
 */
function oracleYears({ name, definition, oracle }: Source): Map<number, OracleYear> {
  const o = oracle as VectorFile;
  if (JSON.stringify(o.definition) !== JSON.stringify(definition)) {
    throw new Error(`conformance/vectors/oracle/docs-example-${name}.json is for another definition than docs/examples/${name}.json; run conformance/generators/generate.py`);
  }
  const c = o.cases.find((x) => x.op === "years" && x.args.from === FIRST_YEAR && x.args.to === LAST_YEAR);
  const years = (c?.expect ?? []) as OracleYear[];
  if (years.length !== LAST_YEAR - FIRST_YEAR + 1) throw new Error(`docs-example-${name}.json has no years case for ${FIRST_YEAR} to ${LAST_YEAR}`);
  return new Map(years.map((y) => [y.year, y]));
}

export interface CalendarTable {
  name: string;
  /** Root-relative URL of the CSV file. */
  href: string;
  csv: string;
  rows: string;
  firstDay: string;
  lastDay: string;
  /** The file's size in kilobytes, rounded. */
  size: string;
  /** The 53-week years in the file, or "none". */
  longYears: string;
}

function build(source: Source): CalendarTable {
  const { name, definition } = source;
  const cal = new FiscalCalendar(definition);
  const first = cal.period("year", FIRST_YEAR);
  const last = cal.period("year", LAST_YEAR);
  const csv = cal.dimensionCsv(first.start, last.end_exclusive);
  crossCheck(name, csv, oracleYears(source));
  const longYears: number[] = [];
  for (let y = FIRST_YEAR; y <= LAST_YEAR; y++) if (cal.period("year", y).has_extra_week) longYears.push(y);
  const rows = csv.split("\n").length - 2;
  return {
    name,
    href: `/tables/${name}.csv`,
    csv,
    rows: rows.toLocaleString("en"),
    firstDay: first.start,
    lastDay: last.last_day,
    size: Math.round(new TextEncoder().encode(csv).length / 1000).toLocaleString("en"),
    longYears: longYears.length > 0 ? longYears.join(", ") : "none",
  };
}

/** Fails the build unless every row's year agrees with the oracle's. */
function crossCheck(name: string, csv: string, years: Map<number, OracleYear>): void {
  const problems: string[] = [];
  if (csv.includes('"')) problems.push("a field is quoted, which this check does not parse");
  const [header, ...lines] = csv.split("\n");
  if (lines.pop() !== "") problems.push("the CSV does not end with a newline");
  const columns = header!.split(",");
  const at = (column: string) => columns.indexOf(column);

  let expectedDay = toDay(years.get(FIRST_YEAR)!.start);
  let y = FIRST_YEAR;
  for (const line of lines) {
    if (problems.length > 5) break;
    const cells = line.split(",");
    const day = toDay(cells[at("date")]!);
    if (day !== expectedDay) problems.push(`row for ${cells[at("date")]} follows ${toIso(expectedDay - 1)}, so a day is missing or repeated`);
    if (day > toDay(years.get(y)!.last_day)) y++;
    const want = years.get(y);
    if (!want) {
      problems.push(`${toIso(day)} is after the last day of fiscal ${LAST_YEAR}`);
      break;
    }
    const expected: Record<string, string> = {
      fiscal_year: String(y),
      year_start: want.start,
      year_last_day: want.last_day,
      day_of_year: String(day - toDay(want.start) + 1),
      year_has_extra_week: String(want.has_extra_week),
    };
    for (const [column, value] of Object.entries(expected)) {
      if (cells[at(column)] !== value) problems.push(`${toIso(day)} ${column}: fiscalclock gave ${cells[at(column)]}, the oracle gives ${value}`);
    }
    expectedDay = day + 1;
  }
  if (y !== LAST_YEAR || expectedDay !== toDay(years.get(LAST_YEAR)!.last_day) + 1) problems.push(`the file does not end on the last day of fiscal ${LAST_YEAR}`);

  if (problems.length > 0) throw new Error(`The calendar table ${name}.csv does not match the oracle's years:\n  ${problems.join("\n  ")}`);
}

const built = Object.fromEntries(SOURCES.map((s) => [s.name, build(s)]));

/** Every table, by file name. */
export const tables: CalendarTable[] = Object.values(built);
/**
 * Each table by its file name with `-` as `_` and a leading `file_`, such as
 * `file_4_4_5` for `4-4-5.csv`: the page's Markdown copy reads only dotted names.
 */
export const byFile: Record<string, CalendarTable> = Object.fromEntries(
  Object.entries(built).map(([name, table]) => [`file_${name.replaceAll("-", "_")}`, table]),
);
