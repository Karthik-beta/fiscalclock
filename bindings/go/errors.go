// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0

package fiscalclock

import (
	"encoding/json"
	"fmt"
	"strings"
)

// ErrorCode is a stable code from the error catalogue in
// https://github.com/Karthik-beta/fiscalclock/blob/main/spec/api-v1.md.
type ErrorCode string

const (
	CodeInvalidJSON             ErrorCode = "INVALID_JSON"
	CodeUnknownField            ErrorCode = "UNKNOWN_FIELD"
	CodeMissingField            ErrorCode = "MISSING_FIELD"
	CodeInvalidType             ErrorCode = "INVALID_TYPE"
	CodeInvalidValue            ErrorCode = "INVALID_VALUE"
	CodeUnsupportedSpecVersion  ErrorCode = "UNSUPPORTED_SPEC_VERSION"
	CodeUnsupportedFeature      ErrorCode = "UNSUPPORTED_FEATURE"
	CodeUnsupportedCombination  ErrorCode = "UNSUPPORTED_COMBINATION"
	CodeWeeksSumMismatch        ErrorCode = "WEEKS_SUM_MISMATCH"
	CodeQuartersSumMismatch     ErrorCode = "QUARTERS_SUM_MISMATCH"
	CodeExtraWeekMissing        ErrorCode = "EXTRA_WEEK_MISSING"
	CodeExtraWeekOutOfRange     ErrorCode = "EXTRA_WEEK_OUT_OF_RANGE"
	CodeShortMonthPolicyMissing ErrorCode = "SHORT_MONTH_POLICY_MISSING"
	CodeSubdivisionYearMismatch ErrorCode = "SUBDIVISION_YEAR_MISMATCH"
	CodeTableNotIncreasing      ErrorCode = "TABLE_NOT_INCREASING"
	CodeStubWithoutFixedYear    ErrorCode = "STUB_WITHOUT_FIXED_YEAR"
	CodeStubOutOfBounds         ErrorCode = "STUB_OUT_OF_BOUNDS"
	CodeRuleConflict            ErrorCode = "RULE_CONFLICT"
	CodeEraNotDefined           ErrorCode = "ERA_NOT_DEFINED"
	CodeExceptionsOverlap       ErrorCode = "EXCEPTIONS_OVERLAP"
	CodeChangeNotOnBoundary     ErrorCode = "CHANGE_NOT_ON_BOUNDARY"
	CodeDefaultSchemeMissing    ErrorCode = "DEFAULT_SCHEME_MISSING"
	CodeInvalidTemplate         ErrorCode = "INVALID_TEMPLATE"
	CodeCenturyPivotMissing     ErrorCode = "CENTURY_PIVOT_MISSING"
	CodeYearNumberCollision     ErrorCode = "YEAR_NUMBER_COLLISION"
	CodeMajorityTie             ErrorCode = "MAJORITY_TIE"
	CodeInvalidDate             ErrorCode = "INVALID_DATE"
	CodeTimestampRejected       ErrorCode = "TIMESTAMP_REJECTED"
	CodeInvalidArgument         ErrorCode = "INVALID_ARGUMENT"
	CodeOutOfRange              ErrorCode = "OUT_OF_RANGE"
	CodePeriodNotFound          ErrorCode = "PERIOD_NOT_FOUND"
	CodeLevelNotNested          ErrorCode = "LEVEL_NOT_NESTED"
	CodeSchemeNotFound          ErrorCode = "SCHEME_NOT_FOUND"
	CodeTemplateMissing         ErrorCode = "TEMPLATE_MISSING"
	CodeLabelNotRecognised      ErrorCode = "LABEL_NOT_RECOGNISED"
	CodeAmbiguousLabel          ErrorCode = "AMBIGUOUS_LABEL"
	CodeInternal                ErrorCode = "INTERNAL"
)

// Error is one error from the core. Match on Code and Path, not on the wording
// of Message or Hint.
type Error struct {
	Code ErrorCode `json:"code"`
	// The JSON path of the wrong field or argument; empty for the whole input.
	Path    string `json:"path"`
	Message string `json:"message"`
	// How to fix it, or empty where the core has no suggestion.
	Hint string `json:"hint"`
	// The candidates or years, for the codes that have them, or nil.
	Details *ErrorDetails `json:"details"`
}

func (e *Error) Error() string {
	path := e.Path
	if path == "" {
		path = "(whole input)"
	}
	text := fmt.Sprintf("%s at %s: %s", e.Code, path, e.Message)
	if e.Hint != "" {
		text += " (hint: " + e.Hint + ")"
	}
	return text
}

// Errors is every error that one call reported. Every error this package returns
// is an Errors with at least one entry. errors.As with an *Error finds the first.
type Errors []*Error

func (e Errors) Error() string {
	texts := make([]string, len(e))
	for i, err := range e {
		texts[i] = err.Error()
	}
	return strings.Join(texts, "\n")
}

// Unwrap lets errors.Is and errors.As look at each error.
func (e Errors) Unwrap() []error {
	list := make([]error, len(e))
	for i, err := range e {
		list[i] = err
	}
	return list
}

// ErrorDetails is what some error codes add. Exactly one field is set.
type ErrorDetails struct {
	// Every period the label could mean, for CodeAmbiguousLabel.
	Candidates []Candidate
	// The affected years, for CodeYearNumberCollision and CodeMajorityTie.
	Years []int
	// The affected years, for CodeRuleConflict.
	Conflicts []RuleConflict
}

// Candidate is one period that an ambiguous label could mean.
type Candidate struct {
	Period Period `json:"period"`
	Scheme string `json:"scheme"`
	Level  Level  `json:"level"`
}

// RuleConflict is one fiscal year in which the rules of an anchored subdivision
// conflict.
type RuleConflict struct {
	Start        Date `json:"start"`
	EndExclusive Date `json:"end_exclusive"`
	// Where the subdivision ends instead, or empty after 9999-12-31.
	SubdivisionEndExclusive Date `json:"subdivision_end_exclusive"`
}

// UnmarshalJSON reads details, whose years are numbers for some codes and
// objects for another.
func (d *ErrorDetails) UnmarshalJSON(data []byte) error {
	var raw struct {
		Candidates []Candidate
		Years      []json.RawMessage
	}
	if err := json.Unmarshal(data, &raw); err != nil {
		return err
	}
	*d = ErrorDetails{Candidates: raw.Candidates}
	for _, year := range raw.Years {
		if year[0] == '{' {
			var conflict RuleConflict
			if err := json.Unmarshal(year, &conflict); err != nil {
				return err
			}
			d.Conflicts = append(d.Conflicts, conflict)
			continue
		}
		var number int
		if err := json.Unmarshal(year, &number); err != nil {
			return err
		}
		d.Years = append(d.Years, number)
	}
	return nil
}

// failed is the errors JSON for a panic in the core, or for running out of its
// 4 GiB of memory. The C ABI returns the same shape.
const failed = `{"errors":[{"code":"INTERNAL","path":"","message":"the library panicked or ran out of memory","hint":"if the arguments are not very long, this is a bug in fiscalclock: report it with the definition, operation and arguments","details":null}]}`

// unmade is the errors JSON for a Calendar that NewCalendar did not make.
const unmade = `{"errors":[{"code":"INVALID_ARGUMENT","path":"","message":"the Calendar was not made by NewCalendar","hint":"use the Calendar that NewCalendar returns, and check its error","details":null}]}`

func internal(message string) error {
	return Errors{{Code: CodeInternal, Message: message}}
}
