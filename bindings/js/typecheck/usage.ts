// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
// Consumer-side type check of the built package (ADR-0030, rule 6). Not run:
// scripts/typecheck.mjs type-checks it in strict mode as a consumer would,
// under nodenext, bundler and node10 module resolution. Each line after
// `@ts-expect-error` must fail to type-check; TypeScript reports a directive
// that is no longer needed, so a type that widens fails CI.

import {
  FiscalCalendar,
  FiscalclockError,
  validate,
  type DimensionRow,
  type ErrorCode,
  type Explanation,
  type Level,
  type Location,
  type Period,
  type PeriodRef,
  type ToDate,
  type ValidateResult,
} from "fiscalclock";

export function closedTypes(cal: FiscalCalendar, err: FiscalclockError): void {
  const level: Level = cal.period("year", 2025).level;
  const code: ErrorCode = err.code;
  const first: ErrorCode = err.errors[0].code;
  console.log(level, code, first);

  // @ts-expect-error "month" is not a Level.
  cal.period("month", 2025);
  // @ts-expect-error Levels are lower case.
  const badLevel: Level = "Year";
  // @ts-expect-error Not in the error catalogue.
  const badCode: ErrorCode = "NOT_A_CODE";
  // @ts-expect-error An error code is a string.
  const widened: number = err.code;
  console.log(badLevel, badCode, widened);
}

export function namedResults(cal: FiscalCalendar): void {
  const loc: Location = cal.locate("2025-03-01");
  const per: Period = loc.period;
  const ref: PeriodRef = { level: "quarter", year: per.year, index: 1 };
  console.log(cal.shift(ref, 1), cal.children(per, "week"), cal.format(ref));

  const rows: DimensionRow[] = cal.dimension("2025-03-01", "2025-03-08");
  const fiscalYear: number = rows[0].fiscal_year;
  const weekIsExtra: boolean = rows[0].week_is_extra_week;
  const weekSeq: number = rows[0].week_seq;
  const label: string | null = rows[0]["label_fy_year"];
  console.log(fiscalYear, weekIsExtra, label);
  // @ts-expect-error Misspelt fixed column.
  console.log(rows[0].fiscal_yaer);
  // @ts-expect-error fiscal_year is a number.
  const asText: string = rows[0].fiscal_year;
  // @ts-expect-error A label column is a string or null.
  const labelNumber: number = rows[0].label_fy_year;

  const covered: Period[] = cal.overlapping("week", "2025-03-01", "2025-04-01");
  const soFar: ToDate = cal.toDate("quarter", "2025-03-01");
  const lastFour: Period[] = cal.trailing("quarter", "2025-03-01", 4);
  console.log(covered, soFar.days, soFar.period.index, lastFour);
  // @ts-expect-error "month" is not a level.
  cal.trailing("month", "2025-03-01", 4);
  // @ts-expect-error n is a number.
  cal.trailing("week", "2025-03-01", "4");
  // @ts-expect-error days is a number.
  const daysText: string = soFar.days;
  console.log(daysText);

  const explained: Explanation = cal.explain("2025-03-01");
  const stepLevel: Level = explained.steps[0].level;
  console.log(asText, labelNumber, stepLevel);
  // @ts-expect-error Misspelt field.
  console.log(explained.step);

  const result: ValidateResult = validate("{}");
  if ("errors" in result) {
    const codes: ErrorCode[] = result.errors.map((e) => e.code);
    const details = result.errors[0].details;
    if (details !== null && "candidates" in details) {
      const scheme: string = details.candidates[0].scheme;
      console.log(scheme);
    }
    console.log(codes);
  } else {
    const calendarId: string = result.calendar_id;
    console.log(calendarId);
    // @ts-expect-error A valid result has no errors.
    console.log(result.errors);
  }

  // @ts-expect-error A period reference needs a year.
  cal.shift({ level: "quarter" }, 1);
}
