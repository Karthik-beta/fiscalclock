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
	"errors"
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
	return decode[InferResult](InferJSON(object{"year_ends": dates(yearEnds), "quarter_ends": dates(quarterEnds)}.text()))
}

// Calendar is a validated definition. It never changes, and it is safe for
// concurrent use, but it runs one call at a time. It holds more than 1 MiB of
// ordinary Go memory, so there is nothing to close. That memory grows with the
// largest result and never shrinks, so after a large Dimension call, drop the
// Calendar to free it. NewCalendar makes one: every operation on a zero or nil
// Calendar is CodeInvalidArgument.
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
func (c *Calendar) ID() string {
	if c == nil {
		return ""
	}
	return c.identity.CalendarID
}

// CanonicalJSON is the canonical form of the definition.
func (c *Calendar) CanonicalJSON() string {
	if c == nil {
		return ""
	}
	return c.identity.Canonical
}

// CallJSON runs one operation and returns the core's JSON unchanged. An error is
// JSON too.
func (c *Calendar) CallJSON(op, args string) string {
	if c == nil || c.in == nil {
		return unmade
	}
	c.mu.Lock()
	defer c.mu.Unlock()
	return c.in.text(func() int32 {
		at := c.in.write(op, args)
		return c.in.core.Xfiscalclock_calendar_call(c.handle, at[0], at[1])
	})
}

// Locate returns the year, quarter, period and week containing a date.
func (c *Calendar) Locate(date Date) (Location, error) {
	return call[Location](c, "locate", object{"date": checked(date)})
}

// Period returns the period with these coordinates.
func (c *Calendar) Period(period PeriodRef) (Period, error) {
	return call[Period](c, "period", coordinates(period))
}

// Shift returns the period n steps away at the same level.
func (c *Calendar) Shift(period PeriodRef, n int) (Period, error) {
	return call[Period](c, "shift", object{"period": coordinates(period), "n": n})
}

// Parent returns the enclosing period one level up.
func (c *Calendar) Parent(period PeriodRef) (Period, error) {
	return call[Period](c, "parent", object{"period": coordinates(period)})
}

// Children returns the periods at a level inside a period, in order.
func (c *Calendar) Children(period PeriodRef, level Level) ([]Period, error) {
	return call[[]Period](c, "children", object{"period": coordinates(period), "level": checked(level)})
}

// Years returns the fiscal years numbered first to last, inclusive.
func (c *Calendar) Years(first, last int) ([]Period, error) {
	return call[[]Period](c, "years", object{"from": first, "to": last})
}

// Format returns the label of a period under the default naming scheme.
func (c *Calendar) Format(period PeriodRef) (string, error) {
	result, err := call[label](c, "format", object{"period": coordinates(period)})
	return result.Label, err
}

// FormatScheme returns the label of a period under a named scheme.
func (c *Calendar) FormatScheme(period PeriodRef, scheme string) (string, error) {
	result, err := call[label](c, "format", object{"period": coordinates(period), "scheme": checked(scheme)})
	return result.Label, err
}

// Parse returns the period that a label names. A label with several meanings is
// CodeAmbiguousLabel, with every one of them in Details.Candidates.
func (c *Calendar) Parse(label string) (Period, error) {
	return call[Period](c, "parse", object{"label": checked(label)})
}

// Dimension returns one row for each day from start up to, but not including,
// endExclusive.
func (c *Calendar) Dimension(start, endExclusive Date) ([]DimensionRow, error) {
	return call[[]DimensionRow](c, "dimension", object{"start": checked(start), "end_exclusive": checked(endExclusive)})
}

// DimensionCSV returns the rows of Dimension as CSV text (RFC 4180).
func (c *Calendar) DimensionCSV(start, endExclusive Date) (string, error) {
	return call[string](c, "dimension_csv", object{"start": checked(start), "end_exclusive": checked(endExclusive)})
}

// Overlapping returns the periods at a level that share a day with the range
// from start up to, but not including, endExclusive, in order.
func (c *Calendar) Overlapping(level Level, start, endExclusive Date) ([]Period, error) {
	return call[[]Period](c, "overlapping", object{"level": checked(level), "start": checked(start), "end_exclusive": checked(endExclusive)})
}

// ToDate returns the period at a level containing a date, and its part up to and
// including that date.
func (c *Calendar) ToDate(level Level, date Date) (ToDate, error) {
	return call[ToDate](c, "to_date", object{"level": checked(level), "date": checked(date)})
}

// Trailing returns the n periods at a level that end with the one containing a
// date, oldest first.
func (c *Calendar) Trailing(level Level, date Date, n int) ([]Period, error) {
	return call[[]Period](c, "trailing", object{"level": checked(level), "date": checked(date), "n": n})
}

// Check compares the start and end of each row with the period the row names.
// ends says whether each row's End is the period's last day or the day after it.
// A label that names no period, or several, is a result and not an error.
func (c *Calendar) Check(rows []CheckRow, ends Ends) (CheckResult, error) {
	objects := make([]object, len(rows))
	for i, row := range rows {
		objects[i] = row.object()
	}
	return call[CheckResult](c, "check", object{"ends": checked(ends), "rows": objects})
}

// Explain returns the rules applied to locate a date, step by step.
func (c *Calendar) Explain(date Date) (Explanation, error) {
	return call[Explanation](c, "explain", object{"date": checked(date)})
}

// Describe states the whole definition as one paragraph of English, for a person
// to confirm.
func (c *Calendar) Describe() (Description, error) {
	return call[Description](c, "describe", object{})
}

func call[T any](c *Calendar, op string, args object) (T, error) {
	return decode[T](c.CallJSON(op, args.text()))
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

// object is a JSON object of arguments.
type object map[string]any

// text writes the object. Its values are numbers, objects and checked strings,
// so the only failure is a string that is not UTF-8. The core reports that one.
func (o object) text() string {
	text, err := json.Marshal(o)
	if err != nil {
		return "\xff"
	}
	return string(text)
}

// checked is a string that is not written if it is not UTF-8. encoding/json
// would replace the invalid bytes, and the core would never see them.
type checked string

func (s checked) MarshalJSON() ([]byte, error) {
	if !utf8.ValidString(string(s)) {
		return nil, errors.New("not UTF-8")
	}
	return json.Marshal(string(s))
}

// dates keeps nil, which is null in JSON.
func dates(days []Date) []checked {
	if days == nil {
		return nil
	}
	texts := make([]checked, len(days))
	for i, day := range days {
		texts[i] = checked(day)
	}
	return texts
}

func coordinates(period PeriodRef) object {
	o := object{"level": checked(period.Level), "year": period.Year, "index": period.Index}
	if period.Level == LevelYear && period.Index == 0 {
		o["index"] = nil
	}
	return o
}

// object holds every name the row has: the core rejects a row with two. A row
// with none has an empty label, as in a dataset with a blank cell.
func (row CheckRow) object() object {
	o := object{}
	if row.PeriodRef != (PeriodRef{}) {
		o = coordinates(row.PeriodRef)
	}
	if row.Label != "" || len(o) == 0 {
		o["label"] = checked(row.Label)
	}
	o["start"] = checked(row.Start)
	o["end"] = checked(row.End)
	return o
}
