// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0

package fiscalclock

import (
	"encoding/json"
	"strings"
)

// Level is a level of the fiscal hierarchy.
type Level string

const (
	LevelYear    Level = "year"
	LevelQuarter Level = "quarter"
	LevelPeriod  Level = "period"
	LevelWeek    Level = "week"
)

// Date is a civil date as ISO 8601 text, YYYY-MM-DD, for the years 0001 to 9999.
// Dates compare in calendar order with <. The core checks the text, so a wrong
// date gives the same error in every language.
//
// A time.Time does not convert to a Date, because its day depends on a time
// zone. Choose the zone, then format it:
// fiscalclock.Date(t.In(zone).Format(time.DateOnly)).
type Date string

// PeriodRef holds the coordinates of a period. Two periods of one calendar are
// the same if their PeriodRefs are equal.
type PeriodRef struct {
	Level Level `json:"level"`
	// The fiscal year number under the default naming scheme.
	Year int `json:"year"`
	// The position within the fiscal year, from 1. A year has none, which is 0.
	Index int `json:"index"`
}

// Period is the half-open interval from Start up to, but not including,
// EndExclusive.
type Period struct {
	PeriodRef
	Start        Date `json:"start"`
	EndExclusive Date `json:"end_exclusive"`
	LastDay      Date `json:"last_day"`
	Days         int  `json:"days"`
	// The number of weeks, or nil where periods are not made of whole weeks.
	Weeks *int `json:"weeks"`
	// Whether it contains, or is, the extra week of a 53-week year.
	HasExtraWeek bool `json:"has_extra_week"`

	// == would compare the Weeks pointers, so it does not compile. Compare
	// PeriodRefs instead.
	_ [0]func()
}

// Location says where a date falls at every level. The DayOf fields count from 1.
type Location struct {
	Date         Date   `json:"date"`
	Year         Period `json:"year"`
	Quarter      Period `json:"quarter"`
	Period       Period `json:"period"`
	Week         Period `json:"week"`
	DayOfYear    int    `json:"day_of_year"`
	DayOfQuarter int    `json:"day_of_quarter"`
	DayOfPeriod  int    `json:"day_of_period"`
	DayOfWeek    int    `json:"day_of_week"`
}

// ToDate is the period containing a date, and its part from its first day up to
// and including that date.
type ToDate struct {
	Period       Period `json:"period"`
	Start        Date   `json:"start"`
	EndExclusive Date   `json:"end_exclusive"`
	Days         int    `json:"days"`
}

// Ends says what the End of a CheckRow is. It has no default.
type Ends string

const (
	EndsInclusive Ends = "inclusive" // the period's last day
	EndsExclusive Ends = "exclusive" // the day after it
)

// CheckRow is a row of a dataset for Check: a period, and the bounds that the
// dataset gives it. Name the period by its Label or by its PeriodRef, not both.
type CheckRow struct {
	Label string
	PeriodRef
	Start Date
	End   Date
}

// CheckStatus is the outcome of Check for one row.
type CheckStatus string

const (
	// The row's bounds are the period's.
	StatusMatch CheckStatus = "match"
	// The start, the end or both differ.
	StatusMismatch CheckStatus = "mismatch"
	// The label or coordinates name no period.
	StatusUnknown CheckStatus = "unknown"
	// The label names more than one period.
	StatusAmbiguous CheckStatus = "ambiguous"
)

// CheckResult has one result for each row, in the order of the rows.
type CheckResult struct {
	Rows   []CheckRowResult `json:"rows"`
	Counts CheckCounts      `json:"counts"`
}

// CheckRowResult is the result of Check for one row.
type CheckRowResult struct {
	Status CheckStatus `json:"status"`
	// The period that the row names, for StatusMatch and StatusMismatch, or nil.
	Period *Period `json:"period"`
	// Why the row names no single period, for StatusUnknown and StatusAmbiguous,
	// or empty.
	Code ErrorCode `json:"code"`
	// Every period that the label could mean, for StatusAmbiguous.
	Candidates []Candidate `json:"candidates"`
}

// CheckCounts is the number of rows with each status.
type CheckCounts struct {
	Match     int `json:"match"`
	Mismatch  int `json:"mismatch"`
	Unknown   int `json:"unknown"`
	Ambiguous int `json:"ambiguous"`
}

// Explanation lists the rules applied to locate a date.
type Explanation struct {
	Date       Date          `json:"date"`
	CalendarID string        `json:"calendar_id"`
	Steps      []ExplainStep `json:"steps"`
}

// ExplainStep is one step of an Explanation. The English wording may change in
// any release.
type ExplainStep struct {
	Level  Level  `json:"level"`
	Rule   string `json:"rule"`
	Result string `json:"result"`
}

// Description is a definition as one paragraph of English, whose wording may
// change in any release.
type Description struct {
	CalendarID string `json:"calendar_id"`
	Text       string `json:"description"`
}

// Identity is what validating a definition gives.
type Identity struct {
	// The first 16 hexadecimal digits of the SHA-256 of Canonical.
	CalendarID string `json:"calendar_id"`
	// The canonical form of the definition, as JSON text.
	Canonical string `json:"canonical"`
}

// InferResult holds the definitions that fit the known period ends.
type InferResult struct {
	Candidates []InferCandidate `json:"candidates"`
}

// InferCandidate is one definition that gives every known date.
type InferCandidate struct {
	// The complete definition, as JSON text.
	Definition json.RawMessage `json:"definition"`
	// The paths in Definition whose values are placeholders for you to decide.
	Undetermined []string `json:"undetermined"`
	// Where it first differs from the first candidate, or nil.
	Diverges *InferDivergence `json:"diverges"`
}

// InferDivergence is the first day that ends a period at Level in only one of
// this candidate and the first one.
type InferDivergence struct {
	Date          Date  `json:"date"`
	Level         Level `json:"level"`
	ThisCandidate bool  `json:"this_candidate"`
}

type label struct {
	Label string
}

// DimensionRow is one day of a date dimension.
type DimensionRow struct {
	Date               Date   `json:"date"`
	CalendarID         string `json:"calendar_id"`
	FiscalYear         int    `json:"fiscal_year"`
	Quarter            int    `json:"quarter"`
	Period             int    `json:"period"`
	Week               int    `json:"week"`
	DayOfYear          int    `json:"day_of_year"`
	DayOfQuarter       int    `json:"day_of_quarter"`
	DayOfPeriod        int    `json:"day_of_period"`
	DayOfWeek          int    `json:"day_of_week"`
	YearStart          Date   `json:"year_start"`
	YearLastDay        Date   `json:"year_last_day"`
	QuarterStart       Date   `json:"quarter_start"`
	QuarterLastDay     Date   `json:"quarter_last_day"`
	PeriodStart        Date   `json:"period_start"`
	PeriodLastDay      Date   `json:"period_last_day"`
	WeekStart          Date   `json:"week_start"`
	WeekLastDay        Date   `json:"week_last_day"`
	YearHasExtraWeek   bool   `json:"year_has_extra_week"`
	PeriodHasExtraWeek bool   `json:"period_has_extra_week"`
	WeekIsExtraWeek    bool   `json:"week_is_extra_week"`
	PeriodOfQuarter    int    `json:"period_of_quarter"`
	WeekOfQuarter      int    `json:"week_of_quarter"`
	WeekOfPeriod       int    `json:"week_of_period"`
	YearSeq            int    `json:"year_seq"`
	QuarterSeq         int    `json:"quarter_seq"`
	PeriodSeq          int    `json:"period_seq"`
	WeekSeq            int    `json:"week_seq"`
	DaysInYear         int    `json:"days_in_year"`
	DaysInQuarter      int    `json:"days_in_quarter"`
	DaysInPeriod       int    `json:"days_in_period"`
	WeeksInYear        int    `json:"weeks_in_year"`

	// The columns that the naming schemes add, by name: label_<scheme>_<level>. A
	// label that cannot be formatted is nil.
	Labels map[string]*string `json:"-"`
}

// UnmarshalJSON reads the fixed columns and the label columns.
func (r *DimensionRow) UnmarshalJSON(data []byte) error {
	type fixed DimensionRow // has no UnmarshalJSON, so this does not recurse
	if err := json.Unmarshal(data, (*fixed)(r)); err != nil {
		return err
	}
	var columns map[string]json.RawMessage
	if err := json.Unmarshal(data, &columns); err != nil {
		return err
	}
	r.Labels = map[string]*string{}
	for name, value := range columns {
		if strings.HasPrefix(name, "label_") {
			var text *string
			if err := json.Unmarshal(value, &text); err != nil {
				return err
			}
			r.Labels[name] = text
		}
	}
	return nil
}
