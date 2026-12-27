// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0

package fiscalclock_test

import (
	"errors"
	"fmt"
	"log"

	fiscalclock "github.com/Karthik-beta/fiscalclock-go"
)

// A 4-5-4 calendar whose year ends on the Saturday nearest 31 January.
const definition = `{"spec_version": 1,
 "year": {"type": "week_based", "anchor": {"edge": "end", "month": 1, "day": "last", "rule": "nearest"}},
 "week": {"starts_on": "sunday", "numbering": "contains_start"},
 "subdivision": {"type": "week_pattern", "periods": [4, 5, 4, 4, 5, 4, 4, 5, 4, 4, 5, 4],
                 "quarters": [3, 3, 3, 3], "extra_week": {"period": 12}},
 "naming": {"default": "fy", "schemes": {"fy": {"year_number": "start",
            "templates": {"year": "FY{yyyy}", "quarter": "Q{q} FY{yyyy}"}}}}}`

func Example() {
	engine, err := fiscalclock.NewEngine()
	if err != nil {
		log.Fatal(err)
	}
	cal, err := engine.NewCalendar(definition)
	if err != nil {
		log.Fatal(err)
	}

	here, err := cal.Locate("2024-02-03")
	if err != nil {
		log.Fatal(err)
	}
	label, err := cal.Format(here.Quarter.PeriodRef)
	if err != nil {
		log.Fatal(err)
	}
	fmt.Println(label, "ends on", here.Quarter.LastDay)

	_, err = cal.Parse("Quarter 4")
	if problem := (*fiscalclock.Error)(nil); errors.As(err, &problem) {
		fmt.Println(problem.Code, "at", problem.Path)
	}
	// Output:
	// Q4 FY2023 ends on 2024-02-03
	// LABEL_NOT_RECOGNISED at label
}
