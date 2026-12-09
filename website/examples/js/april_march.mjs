// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
import { readFileSync } from "node:fs";
import { FiscalCalendar } from "fiscalclock";

const cal = new FiscalCalendar(readFileSync("april-march.json", "utf8"));

const here = cal.locate("2025-06-30");
console.log(cal.format(here.year), "|", cal.format(here.quarter));

for (const quarter of cal.children(here.year, "quarter")) {
  console.log(cal.format(quarter), quarter.start, quarter.last_day);
}
