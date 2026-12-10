// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
/**
 * The date dimension CSV files that the "Calendar tables" page offers for
 * download, one per example definition in docs/examples/, written at build
 * time by the pinned fiscalclock npm package (src/pages/tables/[name].csv.ts).
 *
 * As in landing.ts, fiscalclock's output is only published, never used as an
 * expected value. The build fails unless every row agrees with year bounds
 * worked out here from each definition's year rule by plain date arithmetic,
 * and the 4-5-4 rule agrees with the independent oracle's year bounds in
 * conformance/vectors/oracle/nrf-4-5-4.json.
 */
import { FiscalCalendar } from "fiscalclock";
import aprilMarch from "../../../docs/examples/april-march.json";
import fourFourFive from "../../../docs/examples/4-4-5.json";
import retail454 from "../../../docs/examples/retail-4-5-4.json";
import nrfOracle from "../../../conformance/vectors/oracle/nrf-4-5-4.json";
import type { VectorFile } from "./examples";

/** The fiscal years every file covers, first and last included. */
export const FIRST_YEAR = 2015;
export const LAST_YEAR = 2035;

const DAY = 86_400_000;
const toDay = (iso: string) => Date.parse(`${iso}T00:00:00Z`) / DAY;
const toIso = (day: number) => new Date(day * DAY).toISOString().slice(0, 10);
/** 0 is Sunday, 6 is Saturday. */
const weekday = (day: number) => (((day + 4) % 7) + 7) % 7;

/** The last Saturday on or before a day. */
const saturdayOnOrBefore = (day: number) => day - ((weekday(day) + 1) % 7);

interface Source {
  /** File name in docs/examples/, without .json, and in /tables/. */
  name: string;
  definition: Record<string, unknown>;
  /**
   * The first and last day of fiscal year `y`, worked out from the rule that the
   * definition's `year` block and `year_number` state, without fiscalclock.
   */
  bounds: (y: number) => [number, number];
}

const SOURCES: Source[] = [
  {
    // year.type fixed_date starting 1 April, named by the calendar year it starts in.
    name: "april-march",
    definition: aprilMarch,
    bounds: (y) => [toDay(`${y}-04-01`), toDay(`${y + 1}-03-31`)],
  },
  {
    // Ends on the last Saturday of December, named by the calendar year it ends in.
    name: "4-4-5",
    definition: fourFourFive,
    bounds: (y) => [saturdayOnOrBefore(toDay(`${y - 1}-12-31`)) + 1, saturdayOnOrBefore(toDay(`${y}-12-31`))],
  },
  {
    // Ends on the Saturday nearest 31 January, named by the calendar year it starts in.
    name: "retail-4-5-4",
    definition: retail454,
    bounds: (y) => [saturdayOnOrBefore(toDay(`${y}-01-31`) + 3) + 1, saturdayOnOrBefore(toDay(`${y + 1}-01-31`) + 3)],
  },
];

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

function build({ name, definition, bounds }: Source): CalendarTable {
  const cal = new FiscalCalendar(definition);
  const first = cal.period("year", FIRST_YEAR);
  const last = cal.period("year", LAST_YEAR);
  const csv = cal.dimensionCsv(first.start, last.end_exclusive);
  crossCheck(name, csv, bounds);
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

/** Fails the build unless every row's year agrees with `bounds`. */
function crossCheck(name: string, csv: string, bounds: Source["bounds"]): void {
  const problems: string[] = [];
  if (csv.includes('"')) problems.push("a field is quoted, which this check does not parse");
  const [header, ...lines] = csv.split("\n");
  if (lines.pop() !== "") problems.push("the CSV does not end with a newline");
  const columns = header!.split(",");
  const at = (column: string) => columns.indexOf(column);

  let expectedDay = bounds(FIRST_YEAR)[0];
  let y = FIRST_YEAR;
  for (const line of lines) {
    if (problems.length > 5) break;
    const cells = line.split(",");
    const day = toDay(cells[at("date")]!);
    if (day !== expectedDay) problems.push(`row for ${cells[at("date")]} follows ${toIso(expectedDay - 1)}, so a day is missing or repeated`);
    let [start, lastDay] = bounds(y);
    if (day > lastDay) [start, lastDay] = bounds(++y);
    const want: Record<string, string> = {
      fiscal_year: String(y),
      year_start: toIso(start),
      year_last_day: toIso(lastDay),
      day_of_year: String(day - start + 1),
      year_has_extra_week: String(lastDay - start + 1 === 371),
    };
    for (const [column, value] of Object.entries(want)) {
      if (cells[at(column)] !== value) problems.push(`${toIso(day)} ${column}: fiscalclock gave ${cells[at(column)]}, expected ${value}`);
    }
    expectedDay = day + 1;
  }
  if (y !== LAST_YEAR || expectedDay !== bounds(LAST_YEAR)[1] + 1) problems.push(`the file does not end on the last day of fiscal ${LAST_YEAR}`);

  if (problems.length > 0) throw new Error(`The calendar table ${name}.csv does not match its year rule:\n  ${problems.join("\n  ")}`);
}

/** The 4-5-4 rule above must give the independent oracle's year bounds for every year it lists. */
function checkRetailRule(): void {
  const o = nrfOracle as unknown as VectorFile;
  for (const block of ["year", "week", "subdivision"]) {
    if (JSON.stringify(o.definition[block]) !== JSON.stringify(retail454[block as keyof typeof retail454])) {
      throw new Error(`The oracle's NRF definition differs from docs/examples/retail-4-5-4.json in its ${block} block`);
    }
  }
  const rule = SOURCES.find((s) => s.name === "retail-4-5-4")!.bounds;
  let compared = 0;
  for (const c of o.cases) {
    const want = c.expect as { level?: string; start?: string; last_day?: string } | undefined;
    if (c.op !== "period" || c.args.level !== "year" || !want?.start) continue;
    const [start, lastDay] = rule(c.args.year as number);
    if (toIso(start) !== want.start || toIso(lastDay) !== want.last_day) {
      throw new Error(`The 4-5-4 year rule gives ${toIso(start)} to ${toIso(lastDay)} for fiscal ${c.args.year}; the oracle gives ${want.start} to ${want.last_day}`);
    }
    compared++;
  }
  if (compared === 0) throw new Error("The oracle's NRF vector no longer has year cases to compare the 4-5-4 rule with");
}

checkRetailRule();

const built = Object.fromEntries(SOURCES.map((s) => [s.name, build(s)]));

/** Every table, by file name. */
export const tables: CalendarTable[] = Object.values(built);
export const aprilToMarch = built["april-march"]!;
export const fourFourFiveTable = built["4-4-5"]!;
export const retail = built["retail-4-5-4"]!;
