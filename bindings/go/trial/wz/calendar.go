// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0

// Package fiscalclock answers questions about a fiscal calendar that you
// describe as a JSON definition: which fiscal year, quarter, period and week a
// date falls in, the bounds of any period, and its labels.
//
// Every computation happens in the fiscalclock Rust core, which this package
// runs as a WebAssembly module, without cgo. This package only converts values.
// The operations are specified in
// https://github.com/Karthik-beta/fiscalclock/blob/main/spec/api-v1.md.
package fiscalclock

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"runtime"
	"strconv"
	"strings"
	"sync"
	"unicode/utf8"

	"github.com/tetratelabs/wazero"
	"github.com/tetratelabs/wazero/api"
)

// Engine is the compiled core. Compiling takes much longer than any call, so
// make one and share it: it is safe for concurrent use. There is nothing to
// close; the garbage collector frees it.
type Engine struct {
	runtime wazero.Runtime
	module  wazero.CompiledModule
}

func newRuntime() wazero.Runtime {
	config := wazero.NewRuntimeConfig()
	if os.Getenv("INTERPRETER") != "" {
		config = wazero.NewRuntimeConfigInterpreter()
	}
	return wazero.NewRuntimeWithConfig(context.Background(), config)
}

// NewEngine compiles the core for this machine.
func NewEngine() (*Engine, error) {
	e := &Engine{runtime: newRuntime()}
	var err error
	if e.module, err = e.runtime.CompileModule(context.Background(), []byte(wasm)); err != nil {
		return nil, internal("the WebAssembly module does not compile: " + err.Error())
	}
	in, err := e.instantiate()
	if err != nil {
		return nil, internal("the WebAssembly module does not start: " + err.Error())
	}
	defer in.close()
	if version, ok := in.invoke("fiscalclock_abi_version"); !ok || version>>16 != 1 {
		return nil, internal(fmt.Sprintf("the WebAssembly module has ABI version %#x, and this package needs major version 1", version))
	}
	return e, nil
}

// once runs an export that takes no calendar, in an instance of its own.
func (e *Engine) once(export string, texts ...string) string {
	in, err := e.instantiate()
	if err != nil {
		return failed
	}
	defer in.close()
	return in.call(export, 0, texts...)
}

// ValidateJSON validates a definition and returns the core's JSON unchanged.
func (e *Engine) ValidateJSON(definition string) string {
	return e.once("fiscalclock_validate", definition)
}

// CallJSON runs one operation on a definition and returns the core's JSON
// unchanged. An error is JSON too.
func (e *Engine) CallJSON(definition, op, args string) string {
	return e.once("fiscalclock_call", definition, op, args)
}

// InferJSON runs infer on JSON arguments and returns the core's JSON unchanged.
func (e *Engine) InferJSON(args string) string {
	return e.once("fiscalclock_infer", args)
}

// Validate returns the identity of a definition, or every error in it.
func (e *Engine) Validate(definition string) (Identity, error) {
	return decode[Identity](e.ValidateJSON(definition))
}

// Infer finds the definitions that fit the known last days of fiscal years and,
// if quarterEnds is not nil, of quarters. The Undetermined fields of a
// candidate are placeholders that the dates cannot decide: decide them before
// use.
func (e *Engine) Infer(yearEnds, quarterEnds []Date) (InferResult, error) {
	return decode[InferResult](e.InferJSON(fmt.Sprintf(`{"year_ends":%s,"quarter_ends":%s}`, quoteAll(yearEnds), quoteAll(quarterEnds))))
}

// Calendar is a validated definition. It never changes, and it is safe for
// concurrent use, but it runs one call at a time. There is nothing to close;
// the garbage collector frees it.
type Calendar struct {
	mu       sync.Mutex // guards in
	in       *instance
	handle   uint64
	identity Identity
}

// NewCalendar validates a definition, given as JSON text. The error holds every
// problem that the core found.
func (e *Engine) NewCalendar(definition string) (*Calendar, error) {
	in, err := e.instantiate()
	if err != nil {
		return nil, internal("the WebAssembly module does not start: " + err.Error())
	}
	c := &Calendar{in: in}
	// The runtime holds every open instance, so dropping c is not enough.
	runtime.AddCleanup(c, func(module api.Module) { _ = module.Close(context.Background()) }, in.module)
	handle, text := in.newCalendar(definition)
	if handle == 0 {
		in.close()
		_, err := decode[Identity](text)
		return nil, err
	}
	c.handle = handle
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
	return c.in.call("fiscalclock_calendar_call", c.handle, op, args)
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
	index := strconv.Itoa(period.Index)
	if period.Level == LevelYear && period.Index == 0 {
		index = "null"
	}
	return fmt.Sprintf(`{"level":%s,"year":%d,"index":%s}`, quote(period.Level), period.Year, index)
}
