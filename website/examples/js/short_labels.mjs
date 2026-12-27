// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
import { readFileSync } from "node:fs";
import { FiscalCalendar } from "fiscalclock";

const labels = new FiscalCalendar(readFileSync("short-year-labels.json", "utf8"));

try {
  labels.parse("FY26 Q3");
} catch (error) {
  console.log(error.code);
  for (const { scheme, period } of error.details.candidates) {
    console.log(scheme, period.start, period.last_day);
  }
}

const cal = new FiscalCalendar(readFileSync("last-saturday-september.json", "utf8"));

const quarter = cal.parse("Q1 FY23");
console.log(quarter.level, quarter.year, quarter.index, quarter.start, quarter.last_day);

try {
  cal.parse("q1 fy23");
} catch (error) {
  console.log(error.code);
}
