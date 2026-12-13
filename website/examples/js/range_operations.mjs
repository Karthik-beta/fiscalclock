// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
import { readFileSync } from "node:fs";
import { FiscalCalendar } from "fiscalclock";

const cal = new FiscalCalendar(readFileSync("retail-4-5-4.json", "utf8"));

for (const period of cal.overlapping("quarter", "2023-12-01", "2024-03-01")) {
  console.log(cal.format(period), period.start, period.end_exclusive);
}

const soFar = cal.toDate("quarter", "2024-03-15");
console.log(cal.format(soFar.period), soFar.start, soFar.end_exclusive, soFar.days);

for (const period of cal.trailing("period", "2024-03-15", 3)) {
  console.log(cal.format(period), period.start, period.end_exclusive);
}
