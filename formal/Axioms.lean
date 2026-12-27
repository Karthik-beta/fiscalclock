-- SPDX-FileCopyrightText: The fiscalclock contributors
-- SPDX-License-Identifier: MIT OR Apache-2.0

import FiscalModel

/-! Prints the axioms of each main theorem. CI compares the output with
`axioms.expected.txt`. -/

#print axioms FiscalModel.Date.number_next
#print axioms FiscalModel.Date.next_valid
#print axioms FiscalModel.Date.number_day_one
#print axioms FiscalModel.boundary_spec
#print axioms FiscalModel.secondWeekStart_spec
#print axioms FiscalModel.fixedDate_year_length
#print axioms FiscalModel.weekBased_year_length
#print axioms FiscalModel.weekBased_whole_weeks
#print axioms FiscalModel.week_within
#print axioms FiscalModel.exactly_one_year_and_week
#print axioms FiscalModel.supported_day_in_exactly_one_year_and_week
#print axioms FiscalModel.locate_eq_some_iff
#print axioms FiscalModel.locate_eq_none_iff
#print axioms FiscalModel.firstTarget_spec
#print axioms FiscalModel.first_of_next_month
#print axioms FiscalModel.regular_periods_tile
#print axioms FiscalModel.special_period_empty
#print axioms FiscalModel.exactly_one_year_period_and_week
#print axioms FiscalModel.calendar_locate_eq_some_iff
#print axioms FiscalModel.calendar_locate_eq_none_iff
