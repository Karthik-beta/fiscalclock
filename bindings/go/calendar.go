// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0

// Package fiscalclock answers questions about a fiscal calendar that you
// describe as a JSON definition: which fiscal year, quarter, period and week a
// date falls in, the bounds of any period, and its labels.
//
// Every computation happens in the fiscalclock Rust core, translated to Go
// through WebAssembly, without cgo. This package only converts values.
// The operations are specified in
// https://github.com/Karthik-beta/fiscalclock/blob/main/spec/api-v1.md.
package fiscalclock

import (
	"encoding/json"
	"fmt"
	"strconv"
	"strings"
	"sync"
	"unicode/utf8"
)

// ValidateJSON validates a definition and returns the core's JSON unchanged.
func ValidateJSON(definition string) string {
	in := newInstance()
	return in.text(func() int32 {
		at := in.write(definition)
		return in.core.Xfiscalclock_validate(at[0])
	})
}

// CallJSON runs one operation on a definition and returns the core's JSON
// unchanged. An error is JSON too. To make many calls with one definition, use
// NewCalendar, which validates it once.
func CallJSON(definition, op, args string) string {
	in := newInstance()
	return in.text(func() int32 {
		at := in.write(definition, op, args)
		return in.core.Xfiscalclock_call(at[0], at[1], at[2])
	})
}

// InferJSON runs infer on JSON arguments and returns the core's JSON unchanged.
func InferJSON(args string) string {
	in := newInstance()
	return in.text(func() int32 {
		at := in.write(args)
		return in.core.Xfiscalclock_infer(at[0])
	})
}

// Validate returns the identity of a definition, or every error in it.
func Validate(definition string) (Identity, error) {
	return decode[Identity](ValidateJSON(definition))
}

// Infer finds the definitions that fit the known last days of fiscal years and,
// if quarterEnds is not nil, of quarters. The Undetermined fields of a
// candidate are placeholders that the dates cannot decide: decide them before
// use.
func Infer(yearEnds, quarterEnds []Date) (InferResult, error) {
	return decode[InferResult](InferJSON(fmt.Sprintf(`{"year_ends":%s,"quarter_ends":%s}`, quoteAll(yearEnds), quoteAll(quarterEnds))))
}

// Calendar is a validated definition. It never changes, and it is safe for
// concurrent use, but it runs one call at a time. It holds more than 1 MiB of
// ordinary Go memory, so there is nothing to close.
type Calendar struct {
	mu       sync.Mutex // guards in
	in       *instance
	handle   int32
	identity Identity
}

// NewCalendar validates a definition, given as JSON text. The error holds every
// problem that the core found.
func NewCalendar(definition string) (*Calendar, error) {
	c := &Calendar{in: newInstance()}
	errors := c.in.text(func() int32 {
		at := c.in.write(definition)
		c.handle = c.in.core.Xfiscalclock_calendar_new(at[0], int32(c.in.scratch))
		return c.in.slot() // the errors, or 0
	})
	if errors != "" {
		_, err := decode[Identity](errors)
		return nil, err
	}
	var err error
	if c.identity, err = decode[Identity](c.CallJSON("validate", "{}")); err != nil {
		return nil, err
	}
	return c, nil
}

// ID is the first 16 hexadecimal digits of the SHA-256 of CanonicalJSON.
func (c *Calendar) ID() string { return c.identity.CalendarID }

// CanonicalJSON is the canonical form of the definition.
func (c *Calendar) CanonicalJSON() string { return c.identity.Canonical }

// CallJSON runs one operation and returns the core's JSON unchanged. An error is
// JSON too.
func (c *Calendar) CallJSON(op, args string) string {
	c.mu.Lock()
	defer c.mu.Unlock()
	return c.in.text(func() int32 {
		at := c.in.write(op, args)
		return c.in.core.Xfiscalclock_calendar_call(c.handle, at[0], at[1])
	})
}

// Locate returns the year, quarter, period and week containing a date.
func (c *Calendar) Locate(date Date) (Location, error) {
	return call[Location](c, "locate", `{"date":%s}`, quote(date))
}

// Period returns the period with these coordinates.
func (c *Calendar) Period(period PeriodRef) (Period, error) {
	return call[Period](c, "period", "%s", coordinates(period))
}

// Shift returns the period n steps away at the same level.
func (c *Calendar) Shift(period PeriodRef, n int) (Period, error) {
	return call[Period](c, "shift", `{"period":%s,"n":%d}`, coordinates(period), n)
}

// Parent returns the enclosing period one level up.
func (c *Calendar) Parent(period PeriodRef) (Period, error) {
	return call[Period](c, "parent", `{"period":%s}`, coordinates(period))
}

// Children returns the periods at a level inside a period, in order.
func (c *Calendar) Children(period PeriodRef, level Level) ([]Period, error) {
	return call[[]Period](c, "children", `{"period":%s,"level":%s}`, coordinates(period), quote(level))
}

// Years returns the fiscal years numbered first to last, inclusive.
func (c *Calendar) Years(first, last int) ([]Period, error) {
	return call[[]Period](c, "years", `{"from":%d,"to":%d}`, first, last)
}

// Format returns the label of a period under the default naming scheme.
func (c *Calendar) Format(period PeriodRef) (string, error) {
	result, err := call[label](c, "format", `{"period":%s}`, coordinates(period))
	return result.Label, err
}

// FormatScheme returns the label of a period under a named scheme.
func (c *Calendar) FormatScheme(period PeriodRef, scheme string) (string, error) {
	result, err := call[label](c, "format", `{"period":%s,"scheme":%s}`, coordinates(period), quote(scheme))
	return result.Label, err
}

// Parse returns the period that a label names. A label with several meanings is
// CodeAmbiguousLabel, with every one of them in Details.Candidates.
func (c *Calendar) Parse(label string) (Period, error) {
	return call[Period](c, "parse", `{"label":%s}`, quote(label))
}

// Dimension returns one row for each day from start up to, but not including,
// endExclusive.
func (c *Calendar) Dimension(start, endExclusive Date) ([]DimensionRow, error) {
	return call[[]DimensionRow](c, "dimension", `{"start":%s,"end_exclusive":%s}`, quote(start), quote(endExclusive))
}

// DimensionCSV returns the rows of Dimension as CSV text (RFC 4180).
func (c *Calendar) DimensionCSV(start, endExclusive Date) (string, error) {
	return call[string](c, "dimension_csv", `{"start":%s,"end_exclusive":%s}`, quote(start), quote(endExclusive))
}

// Overlapping returns the periods at a level that share a day with the range
// from start up to, but not including, endExclusive, in order.
func (c *Calendar) Overlapping(level Level, start, endExclusive Date) ([]Period, error) {
	return call[[]Period](c, "overlapping", `{"level":%s,"start":%s,"end_exclusive":%s}`, quote(level), quote(start), quote(endExclusive))
}

// ToDate returns the period at a level containing a date, and its part up to and
// including that date.
func (c *Calendar) ToDate(level Level, date Date) (ToDate, error) {
	return call[ToDate](c, "to_date", `{"level":%s,"date":%s}`, quote(level), quote(date))
}

// Trailing returns the n periods at a level that end with the one containing a
// date, oldest first.
func (c *Calendar) Trailing(level Level, date Date, n int) ([]Period, error) {
	return call[[]Period](c, "trailing", `{"level":%s,"date":%s,"n":%d}`, quote(level), quote(date), n)
}

// Check compares the start and end of each row with the period the row names.
// ends says whether each row's End is the period's last day or the day after it.
// A label that names no period, or several, is a result and not an error.
func (c *Calendar) Check(rows []CheckRow, ends Ends) (CheckResult, error) {
	texts := make([]string, len(rows))
	for i, row := range rows {
		texts[i] = row.text()
	}
	return call[CheckResult](c, "check", `{"ends":%s,"rows":[%s]}`, quote(ends), strings.Join(texts, ","))
}

// Explain returns the rules applied to locate a date, step by step.
func (c *Calendar) Explain(date Date) (Explanation, error) {
	return call[Explanation](c, "explain", `{"date":%s}`, quote(date))
}

// Describe states the whole definition as one paragraph of English, for a person
// to confirm.
func (c *Calendar) Describe() (Description, error) {
	return call[Description](c, "describe", "{}")
}

func call[T any](c *Calendar, op, format string, args ...any) (T, error) {
	return decode[T](c.CallJSON(op, fmt.Sprintf(format, args...)))
}

// decode reads the core's JSON as a T, or as the errors it holds.
func decode[T any](text string) (T, error) {
	var result T
	// spec/api-v1.md fixes the key order and allows no whitespace, so this prefix
	// marks every error and nothing else.
	if strings.HasPrefix(text, `{"errors":`) {
		var failure struct{ Errors Errors }
		if err := json.Unmarshal([]byte(text), &failure); err != nil {
			return result, internal("the core's errors cannot be read: " + err.Error())
		}
		return result, failure.Errors
	}
	if err := json.Unmarshal([]byte(text), &result); err != nil {
		return result, internal("the core's result cannot be read: " + err.Error())
	}
	return result, nil
}

// quote writes a JSON string. encoding/json would replace invalid UTF-8, so it
// is passed on as an invalid byte, which the core reports.
func quote[S ~string](text S) string {
	if !utf8.ValidString(string(text)) {
		return "\"\xff\""
	}
	quoted, _ := json.Marshal(string(text)) // a string never fails
	return string(quoted)
}

// quoteAll writes a JSON array, or null for nil.
func quoteAll(dates []Date) string {
	if dates == nil {
		return "null"
	}
	quoted := make([]string, len(dates))
	for i, date := range dates {
		quoted[i] = quote(date)
	}
	return "[" + strings.Join(quoted, ",") + "]"
}

func coordinates(period PeriodRef) string {
	return "{" + coordinateKeys(period) + "}"
}

func coordinateKeys(period PeriodRef) string {
	index := strconv.Itoa(period.Index)
	if period.Level == LevelYear && period.Index == 0 {
		index = "null"
	}
	return fmt.Sprintf(`"level":%s,"year":%d,"index":%s`, quote(period.Level), period.Year, index)
}

// text writes a row with every name it has: the core rejects a row with two. A
// row with none has an empty label, as in a dataset with a blank cell.
func (row CheckRow) text() string {
	var name string
	if row.PeriodRef != (PeriodRef{}) {
		name = coordinateKeys(row.PeriodRef) + ","
	}
	if row.Label != "" || name == "" {
		name += `"label":` + quote(row.Label) + ","
	}
	return "{" + name + `"start":` + quote(row.Start) + `,"end":` + quote(row.End) + "}"
}
