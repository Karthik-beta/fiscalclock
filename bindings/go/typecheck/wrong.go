// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0

//go:build typecheck

// Package typecheck holds calls that must not compile. TestWrongTypesDoNotCompile
// builds it and expects an error on each line after a comment that starts with
// "wrong". A plain string constant such as "decade" does compile as a Level, so
// the core rejects it instead.
package typecheck

import (
	"time"

	fiscalclock "github.com/Karthik-beta/fiscalclock-go"
)

func calls(cal *fiscalclock.Calendar, text string, period fiscalclock.Period, rows []fiscalclock.CheckRow) {
	// wrong: a time.Time is not a Date
	cal.Locate(time.Now())
	// wrong: nor does it convert to one
	cal.Locate(fiscalclock.Date(time.Now()))
	// wrong: a string variable is not a Date
	cal.Locate(text)
	// wrong: a string variable is not a Level
	cal.Children(period.PeriodRef, text)
	// wrong: an error code is not a Level
	cal.Children(period.PeriodRef, fiscalclock.CodeInternal)
	// wrong: the meaning of the ends has no default
	cal.Check(rows)
	// wrong: a string variable is not an Ends
	cal.Check(rows, text)
	// wrong: == would compare pointers
	_ = period == period
}
