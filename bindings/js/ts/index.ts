// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
// Every computation happens in the Rust core, compiled to WebAssembly. This
// module only converts JavaScript values to the core's JSON API and back, so
// results are identical to the Rust crate and the Python package. The
// definition format and operations are specified at
// https://github.com/Karthik-beta/fiscalclock/tree/main/spec.

import {
  Calendar as WasmCalendar,
  call as wasmCall,
  coreVersion as wasmCoreVersion,
  infer as wasmInfer,
  timestampRejected,
  validate as wasmValidate,
} from "../dist/wasm/fiscalclock_wasm.js";

/** A level of the fiscal hierarchy. */
export type Level = "year" | "quarter" | "period" | "week";

/** A stable error code from the catalogue in `spec/api-v1.md`. */
export type ErrorCode =
  | "INVALID_JSON"
  | "UNKNOWN_FIELD"
  | "MISSING_FIELD"
  | "INVALID_TYPE"
  | "INVALID_VALUE"
  | "UNSUPPORTED_SPEC_VERSION"
  | "UNSUPPORTED_FEATURE"
  | "UNSUPPORTED_COMBINATION"
  | "WEEKS_SUM_MISMATCH"
  | "QUARTERS_SUM_MISMATCH"
  | "EXTRA_WEEK_MISSING"
  | "EXTRA_WEEK_OUT_OF_RANGE"
  | "SHORT_MONTH_POLICY_MISSING"
  | "SUBDIVISION_YEAR_MISMATCH"
  | "TABLE_NOT_INCREASING"
  | "STUB_WITHOUT_FIXED_YEAR"
  | "STUB_OUT_OF_BOUNDS"
  | "RULE_CONFLICT"
  | "ERA_NOT_DEFINED"
  | "EXCEPTIONS_OVERLAP"
  | "CHANGE_NOT_ON_BOUNDARY"
  | "DEFAULT_SCHEME_MISSING"
  | "INVALID_TEMPLATE"
  | "CENTURY_PIVOT_MISSING"
  | "YEAR_NUMBER_COLLISION"
  | "MAJORITY_TIE"
  | "INVALID_DATE"
  | "TIMESTAMP_REJECTED"
  | "INVALID_ARGUMENT"
  | "OUT_OF_RANGE"
  | "PERIOD_NOT_FOUND"
  | "LEVEL_NOT_NESTED"
  | "SCHEME_NOT_FOUND"
  | "TEMPLATE_MISSING"
  | "LABEL_NOT_RECOGNISED"
  | "AMBIGUOUS_LABEL"
  | "INTERNAL";

/** A fiscal period: the half-open interval `[start, end_exclusive)`. Dates are ISO `YYYY-MM-DD` strings. */
export interface Period {
  level: Level;
  year: number;
  index: number | null;
  start: string;
  end_exclusive: string;
  last_day: string;
  days: number;
  weeks: number | null;
  has_extra_week: boolean;
}

/** Where a date falls at every level. */
export interface Location {
  date: string;
  year: Period;
  quarter: Period;
  period: Period;
  week: Period;
  day_of_year: number;
  day_of_quarter: number;
  day_of_period: number;
  day_of_week: number;
}

/** The period containing a date, and its part from its first day up to that date (`toDate`). */
export interface ToDate {
  period: Period;
  start: string;
  end_exclusive: string;
  days: number;
}

/** A period, or just its coordinates. */
export type PeriodRef = Pick<Period, "level" | "year" | "index">;

/** An ISO `YYYY-MM-DD` string or a `Temporal.PlainDate`. */
export type DateLike = string | { readonly [Symbol.toStringTag]: "Temporal.PlainDate"; toString(): string };

/** One period an ambiguous label could denote. */
export interface Candidate {
  period: Period;
  scheme: string;
  level: Level;
}

/** A row of `check`: a period, named by a label or by coordinates, and the bounds a dataset gives it. */
export type CheckRow = { start: DateLike; end: DateLike } & (
  | { label: string; level?: null }
  | { label?: null; level: Level; year: number; index?: number | null }
);

/** The result of `check` for one row. */
export type CheckRowResult =
  /** The row names `period`, and its bounds are the period's (`match`) or differ from them (`mismatch`). */
  | { status: "match" | "mismatch"; period: Period; code: null; candidates: Candidate[] }
  /** The row's label or coordinates denote no period; `code` says why. */
  | { status: "unknown"; period: null; code: "LABEL_NOT_RECOGNISED" | "OUT_OF_RANGE" | "PERIOD_NOT_FOUND"; candidates: Candidate[] }
  /** The row's label denotes more than one period: every one is in `candidates`. */
  | { status: "ambiguous"; period: null; code: "AMBIGUOUS_LABEL"; candidates: Candidate[] };

/** The result of `check`: one result per row, in the order of the rows, and the number of rows with each status. */
export interface CheckResult {
  rows: CheckRowResult[];
  counts: { match: number; mismatch: number; unknown: number; ambiguous: number };
}

/** One fiscal year in which an `anchored` subdivision's rules conflict. */
export interface RuleConflict {
  start: string;
  end_exclusive: string;
  /** `null` when that day would be after 9999-12-31. */
  subdivision_end_exclusive: string | null;
}

/**
 * `candidates` comes with `AMBIGUOUS_LABEL` (spec/api-v1.md), `years` with
 * `YEAR_NUMBER_COLLISION` and `MAJORITY_TIE` as numbers, and with
 * `RULE_CONFLICT` as fiscal years identified by dates (spec/definition-v1.md).
 * Every other code has `null`.
 */
export type ErrorDetails = null | { candidates: Candidate[] } | { years: number[] } | { years: RuleConflict[] };

/** One error from the core. */
export interface ErrorObject {
  code: ErrorCode;
  path: string;
  message: string;
  hint: string | null;
  details: ErrorDetails;
}

/** The result of `validate` for a valid definition. */
export interface ValidateOk {
  ok: true;
  calendar_id: string;
  canonical: string;
}

/** The result of `validate` for an invalid definition. */
export interface ValidateErrors {
  errors: ErrorObject[];
}

export type ValidateResult = ValidateOk | ValidateErrors;

/**
 * One row of `dimension`: the fixed columns of spec/api-v1.md, then one
 * `label_<scheme>_<level>` column per template. The definition's naming
 * schemes name the label columns, so they are an open map; a label that
 * cannot be formatted is `null`.
 */
export interface DimensionRow {
  date: string;
  calendar_id: string;
  fiscal_year: number;
  quarter: number;
  period: number;
  week: number;
  day_of_year: number;
  day_of_quarter: number;
  day_of_period: number;
  day_of_week: number;
  year_start: string;
  year_last_day: string;
  quarter_start: string;
  quarter_last_day: string;
  period_start: string;
  period_last_day: string;
  week_start: string;
  week_last_day: string;
  year_has_extra_week: boolean;
  period_has_extra_week: boolean;
  week_is_extra_week: boolean;
  period_of_quarter: number;
  week_of_quarter: number;
  week_of_period: number;
  year_seq: number;
  quarter_seq: number;
  period_seq: number;
  week_seq: number;
  days_in_year: number;
  days_in_quarter: number;
  days_in_period: number;
  weeks_in_year: number;
  [label: `label_${string}`]: string | null;
}

/** One step of `explain`. Its `rule` and `result` are English for people; the wording may change in any release. */
export interface ExplainStep {
  level: Level;
  rule: string;
  result: string;
}

/** The result of `explain`. */
export interface Explanation {
  date: string;
  calendar_id: string;
  steps: ExplainStep[];
}

/** The result of `describe`. `description` is one paragraph of English for people; the wording may change in any release. */
export interface Description {
  calendar_id: string;
  description: string;
}

/** A complete definition of one of the shapes `infer` covers. */
export interface InferredDefinition {
  spec_version: 1;
  year:
    | { type: "fixed_date"; start: { month: number; day: number }; short_month: null }
    | { type: "week_based"; anchor: { edge: "end"; month: number; day: "last"; rule: "last" | "nearest" } };
  week: { starts_on: "monday" | "tuesday" | "wednesday" | "thursday" | "friday" | "saturday" | "sunday"; numbering: "contains_start" };
  subdivision:
    | { type: "calendar_months"; month_start_day: number; quarters: number[] }
    | { type: "week_pattern"; periods: number[]; quarters: number[]; extra_week: { period: number } };
  naming: {
    default: string;
    schemes: Record<string, { year_number: "end" | "majority"; offset: number; century_pivot: null; templates: { year: string } }>;
  };
}

/** The first day that ends a period at `level` in only one of this candidate and the first one; `this_candidate` says in which. */
export interface InferDivergence {
  date: string;
  level: "year" | "quarter" | "period";
  this_candidate: boolean;
}

/**
 * One definition that gives every known date. The fields of `definition` that
 * `undetermined` lists are placeholders for you to decide.
 */
export interface InferCandidate {
  definition: InferredDefinition;
  undetermined: ("naming" | "subdivision" | "subdivision.extra_week.period" | "week.starts_on")[];
  diverges: InferDivergence | null;
}

/** The result of `infer`. */
export interface InferResult {
  candidates: InferCandidate[];
}

/** An error from the core, with its stable `code` and JSON `path`. `errors` holds every error reported. */
export class FiscalclockError extends Error {
  readonly errors: ErrorObject[];
  readonly code: ErrorCode;
  readonly path: string;
  readonly hint: string | null;
  readonly details: ErrorDetails;

  constructor(errors: ErrorObject[]) {
    const first = errors[0];
    let text = `${first.code} at ${first.path || "(whole input)"}: ${first.message}`;
    if (first.hint) text += ` (hint: ${first.hint})`;
    if (errors.length > 1) text += `; and ${errors.length - 1} more`;
    super(text);
    this.name = "FiscalclockError";
    this.errors = errors;
    this.code = first.code;
    this.path = first.path;
    this.hint = first.hint;
    this.details = first.details;
  }
}

/** The version of the Rust core compiled into this package. */
export const coreVersion: () => string = wasmCoreVersion;

const TIMESTAMP_TAGS = new Set(["[object Date]", "[object Temporal.PlainDateTime]", "[object Temporal.ZonedDateTime]", "[object Temporal.Instant]"]);

function fromErrorsJson(text: string): FiscalclockError {
  return new FiscalclockError((JSON.parse(text) as { errors: ErrorObject[] }).errors);
}

function dateArg(value: unknown, name: string): unknown {
  const tag = Object.prototype.toString.call(value);
  // A Date is an instant: its calendar day depends on the time zone.
  if (value instanceof Date || TIMESTAMP_TAGS.has(tag)) throw fromErrorsJson(timestampRejected(name));
  if (tag === "[object Temporal.PlainDate]") return String(value);
  // Strings and other JSON values go to the core, which reports INVALID_DATE
  // or INVALID_ARGUMENT for them, so the error matches the other languages.
  if (value === null || ["string", "number", "boolean"].includes(typeof value)) return value;
  return { unsupported_type: tag.slice(8, -1) };
}

function periodArg(period: PeriodRef): unknown {
  // Anything that is not an object goes to the core, which reports it at "period".
  if (period === null || typeof period !== "object") return period;
  return { level: period.level, year: period.year, index: period.index ?? null };
}

function checkRowArg(row: unknown, path: string): unknown {
  // As for a period: the core reads only these keys, and reports a row that is not an object at `path`.
  if (row === null || typeof row !== "object") return row;
  const { label, level, year, index, start, end } = row as Record<string, unknown>;
  const date = (value: unknown, key: string) => (value === undefined ? value : dateArg(value, `${path}.${key}`));
  return { label, level, year, index, start: date(start, "start"), end: date(end, "end") };
}

// A BigInt becomes {"unsupported_type": "BigInt"}, which the core reports at
// its path. Input JSON cannot represent at all (a cycle, or nesting too deep)
// becomes empty text, which the core rejects at path "".
function jsonText(value: unknown): string {
  try {
    return JSON.stringify(value, (_key, v: unknown) => (typeof v === "bigint" ? { unsupported_type: "BigInt" } : v)) ?? "";
  } catch {
    return "";
  }
}

function definitionText(definition: string | object): string {
  if (typeof definition === "string") return definition;
  // undefined, functions, symbols and BigInts have no JSON form. JSON null
  // makes the core report that the definition is not an object, as it does
  // for a number.
  return jsonText(["object", "number", "boolean"].includes(typeof definition) ? definition : null);
}

/** Validates a definition. Returns the result object; does not throw for an invalid definition. */
export function validate(definition: string | object): ValidateResult {
  return JSON.parse(wasmValidate(definitionText(definition))) as ValidateResult;
}

/** Validates definition text and returns the core's JSON unchanged. */
export function validateJson(definition: string): string {
  return wasmValidate(definition);
}

/** Runs one operation on JSON text and returns the core's JSON unchanged. */
export function callJson(definition: string, op: string, args: string): string {
  return wasmCall(definition, op, args);
}

function datesArg(values: unknown, name: string): unknown {
  // Anything that is not an array goes to the core, which reports it at `name`.
  return Array.isArray(values) ? values.map((v, i) => dateArg(v, `${name}[${i}]`)) : dateArg(values, name);
}

/**
 * The definitions that fit the known last days of fiscal years and quarters.
 * Every candidate gives every date. Its `undetermined` fields are placeholders
 * that the dates cannot decide, so decide them before use.
 */
export function infer(yearEnds: readonly DateLike[], quarterEnds: readonly DateLike[] = []): InferResult {
  const out = JSON.parse(
    wasmInfer(jsonText({ year_ends: datesArg(yearEnds, "year_ends"), quarter_ends: datesArg(quarterEnds, "quarter_ends") })),
  ) as InferResult | ValidateErrors;
  if ("errors" in out) throw new FiscalclockError(out.errors);
  return out;
}

/** Runs `infer` on JSON arguments and returns the core's JSON unchanged. */
export function inferJson(args: string): string {
  return wasmInfer(args);
}

/** A calendar built from a validated definition. Throws `FiscalclockError` if the definition is invalid. */
export class FiscalCalendar {
  readonly #cal: WasmCalendar;

  constructor(definition: string | object) {
    try {
      this.#cal = new WasmCalendar(definitionText(definition));
    } catch (e) {
      throw typeof e === "string" ? fromErrorsJson(e) : e;
    }
  }

  /** The first 16 hex digits of the SHA-256 of the canonical form. */
  get calendarId(): string {
    return this.#cal.calendarId;
  }

  /** The canonical form of the definition. */
  get canonicalJson(): string {
    return this.#cal.canonicalJson;
  }

  /** Runs operation `op` with JSON arguments; returns the core's JSON unchanged. */
  callJson(op: string, args: string): string {
    return this.#cal.callJson(op, args);
  }

  #call<T>(op: string, args: Record<string, unknown>): T {
    const out: unknown = JSON.parse(this.#cal.callJson(op, jsonText(args)));
    if (out !== null && typeof out === "object" && !Array.isArray(out) && "errors" in out) {
      throw new FiscalclockError((out as { errors: ErrorObject[] }).errors);
    }
    return out as T;
  }

  /** The year, quarter, period and week containing `date`. */
  locate(date: DateLike): Location {
    return this.#call("locate", { date: dateArg(date, "date") });
  }

  /** The period with coordinates `(level, year, index)`; omit `index` for a year. */
  period(level: Level, year: number, index?: number | null): Period {
    return this.#call("period", index == null ? { level, year } : { level, year, index });
  }

  /** The period `n` steps away at the same level. */
  shift(period: PeriodRef, n: number): Period {
    return this.#call("shift", { period: periodArg(period), n });
  }

  /** The enclosing period one level up. */
  parent(period: PeriodRef): Period {
    return this.#call("parent", { period: periodArg(period) });
  }

  /** The periods at `level` inside `period`, in order. */
  children(period: PeriodRef, level: Level): Period[] {
    return this.#call("children", { period: periodArg(period), level });
  }

  /** The fiscal years numbered `first` to `last` inclusive. */
  years(first: number, last: number): Period[] {
    return this.#call("years", { from: first, to: last });
  }

  /** The label of `period` under `scheme`, or the default scheme. */
  format(period: PeriodRef, scheme?: string): string {
    const args: Record<string, unknown> = { period: periodArg(period) };
    if (scheme !== undefined) args.scheme = scheme;
    return this.#call<{ label: string }>("format", args).label;
  }

  /** The period a label names. Throws with code `AMBIGUOUS_LABEL` when several match. */
  parse(label: string): Period {
    return this.#call("parse", { label });
  }

  /** One row per day in `[start, endExclusive)`. */
  dimension(start: DateLike, endExclusive: DateLike): DimensionRow[] {
    return this.#call("dimension", { start: dateArg(start, "start"), end_exclusive: dateArg(endExclusive, "end_exclusive") });
  }

  /** The rows of `dimension` as RFC 4180 CSV text. */
  dimensionCsv(start: DateLike, endExclusive: DateLike): string {
    return this.#call("dimension_csv", { start: dateArg(start, "start"), end_exclusive: dateArg(endExclusive, "end_exclusive") });
  }

  /** The periods at `level` that share a day with `[start, endExclusive)`, in order. */
  overlapping(level: Level, start: DateLike, endExclusive: DateLike): Period[] {
    return this.#call("overlapping", { level, start: dateArg(start, "start"), end_exclusive: dateArg(endExclusive, "end_exclusive") });
  }

  /** The period at `level` containing `date`, and its range up to and including `date`. */
  toDate(level: Level, date: DateLike): ToDate {
    return this.#call("to_date", { level, date: dateArg(date, "date") });
  }

  /** The `n` periods at `level` ending with the one containing `date`, oldest first. */
  trailing(level: Level, date: DateLike, n: number): Period[] {
    return this.#call("trailing", { level, date: dateArg(date, "date"), n });
  }

  /**
   * Compares the start and end of each row with the period the row names.
   * `ends` says whether each row's `end` is the period's last day
   * (`"inclusive"`) or the day after it (`"exclusive"`). It has no default. A
   * label that denotes no period, or several, is a result and does not throw.
   */
  check(rows: readonly CheckRow[], ends: "inclusive" | "exclusive"): CheckResult {
    const values: unknown = Array.isArray(rows) ? rows.map((row, i) => checkRowArg(row, `rows[${i}]`)) : rows;
    return this.#call("check", { ends, rows: values });
  }

  /** The rules applied to locate `date`, step by step. */
  explain(date: DateLike): Explanation {
    return this.#call("explain", { date: dateArg(date, "date") });
  }

  /** The whole definition as one paragraph of English, for a person to confirm. */
  describe(): Description {
    return this.#call("describe", {});
  }
}
