// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
// The FISCAL.LABEL custom function. It only converts Excel values; fiscalclock does the calendar work.

const DAY = 86_400_000;
const LEVELS = ["year", "quarter", "period", "week"];

/** An error for a cell: `#VALUE!` with a message that starts with a fiscalclock error code. */
function cellError(message) {
  return new CustomFunctions.Error(CustomFunctions.ErrorCode.invalidValue, message);
}

/**
 * The YYYY-MM-DD form of a cell value. Text is passed on for fiscalclock to read.
 * A number is an Excel serial date in the workbook's date system.
 */
export function toIsoDate(value, date1904) {
  if (typeof value === "string") return value;
  if (typeof value !== "number") throw cellError("INVALID_DATE: the date is not a date or YYYY-MM-DD text");
  if (!Number.isInteger(value)) throw cellError("TIMESTAMP_REJECTED: the date has a time; pass a whole date, such as INT(A1)");
  // 0 is also what an empty cell can give, so it is refused in both systems.
  if (value < 1) throw cellError("INVALID_DATE: the cell is empty or before the first Excel date");
  let epoch = Date.UTC(1904, 0, 1);
  if (!date1904) {
    // Excel's 1900 system counts a 29 February 1900 (serial 60) that did not exist,
    // so serials before it are one day off from those after it.
    if (value === 60) throw cellError("INVALID_DATE: serial 60 is 29 February 1900, which did not exist");
    epoch = value < 60 ? Date.UTC(1899, 11, 31) : Date.UTC(1899, 11, 30);
  }
  const date = new Date(epoch + value * DAY);
  if (!(date.getUTCFullYear() <= 9999)) throw cellError("INVALID_DATE: the date is after 9999-12-31");
  return date.toISOString().slice(0, 10);
}

let system;
/**
 * Whether the workbook uses the 1904 date system. Excel's JavaScript API has no
 * property for it, so this asks Excel for the serial of 2000-01-01.
 * shortcut: read once per session; reopen the workbook after changing the setting.
 */
function uses1904() {
  system ??= Excel.run(async (context) => {
    const serial = context.workbook.functions.date(2000, 1, 1);
    serial.load("value");
    await context.sync();
    if (serial.value !== 36526 && serial.value !== 35064) throw cellError("INVALID_DATE: unknown workbook date system");
    return serial.value === 35064;
  }).catch((error) => {
    system = undefined;
    throw error;
  });
  return system;
}

let library;
let failures = 0;
/**
 * fiscalclock, loaded on first use, so that the function is registered before the
 * WebAssembly module arrives. A module that failed to load keeps its error for as
 * long as the page lives, so the next try asks for it under a new URL.
 */
function load() {
  library ??= import(failures ? `${import.meta.resolve("fiscalclock")}?retry=${failures}` : "fiscalclock").catch((error) => {
    library = undefined;
    failures += 1;
    throw error;
  });
  return library;
}

let last = {};

/** The label of the period at `level` that contains `date`, under the definition's default scheme. */
export async function label(date, level, definition) {
  const name = String(level).toLowerCase();
  if (!LEVELS.includes(name)) throw cellError(`INVALID_ARGUMENT: level is ${LEVELS.join(", ")}`);
  const iso = toIsoDate(date, typeof date === "number" && (await uses1904()));
  const { FiscalCalendar, FiscalclockError } = await load();
  try {
    if (last.definition !== definition) last = { definition, calendar: new FiscalCalendar(String(definition)) };
    return last.calendar.format(last.calendar.locate(iso)[name]);
  } catch (error) {
    if (error instanceof FiscalclockError) throw cellError(error.message);
    throw error;
  }
}

globalThis.CustomFunctions?.associate("LABEL", label);
