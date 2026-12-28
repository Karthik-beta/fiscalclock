# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Negative controls for the Kani proofs of the core (ADR-0054).

Each control makes one mistake in the Rust code that a proof covers, runs that
proof, and requires Kani to find an input for which one of the proof's own
assertions fails. A compile error, a timeout or a panic elsewhere in the code
does not count. Every proof needs at least one control.

Standard library only. ``python -I scripts/kani_controls.py`` runs every control
and needs Kani, so it runs in ``.github/workflows/kani-controls.yml``; it edits
the source files and restores them. ``--check`` runs no proof: it checks that
every proof has a control, that every edit still fits the code and that
``kani.yml`` runs every module of proofs.
"""

import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "crates" / "core" / "src"
WORKFLOW = ROOT / ".github" / "workflows" / "kani.yml"

# (proof, file, code, the same code with a mistake)
CONTROLS = [
    # 30 February exists.
    ("date::proofs::from_ymd_accepts_exactly_the_supported_dates_and_ymd_returns_them", "date.rs",
     "day > days_in_month(year, month)", "day > 31"),
    # February belongs to the year before.
    ("date::proofs::every_day_number_is_one_supported_date", "date.rs",
     "era * 400 + if month <= 2", "era * 400 + if month <= 1"),
    # 1900 is a leap year.
    ("date::proofs::the_next_day_number_is_the_next_calendar_date", "date.rs",
     "doe / 1460 + doe / 36_524", "doe / 1460"),
    ("date::proofs::the_range_runs_from_0001_01_01_to_9999_12_31", "date.rs",
     "Date(days_from_civil(9999, 12, 31))", "Date(days_from_civil(9999, 12, 30))"),
    # The last supported date is out of range.
    ("date::proofs::checked_add_days_is_exact_and_returns_none_exactly_outside_the_range", "date.rs",
     "(Date::MIN..=Date::MAX)", "(Date::MIN..Date::MAX)"),
    # Weekdays before 1970 are wrong.
    ("date::proofs::weekday_advances_by_one_each_day", "date.rs",
     "(self.0 + 3).rem_euclid(7)", "((self.0 + 3) % 7)"),
    # Only years before 1 are wrong, which the proofs of date.rs do not cover.
    ("timeline::proofs::civil_dates_are_consecutive_in_every_year_used", "date.rs",
     "{ y - 399 }", "{ y - 799 }"),
    # short_month "next" skips a day.
    ("timeline::proofs::fixed_date_years_have_365_or_366_days", "timeline.rs",
     "Date::civil(year, month, len).add(1)", "Date::civil(year, month, len).add(2)"),
    # Every fiscal year starts a month late.
    ("timeline::proofs::fixed_date_years_start_in_their_calendar_year", "timeline.rs",
     "year * 12 + month as i32 - 1", "year * 12 + month as i32"),
    ("timeline::proofs::anchor_targets_are_the_day_named_in_the_month", "timeline.rs",
     "AnchorDay::Last => days_in_month(y, month)", "AnchorDay::Last => 28"),
    # The month's length is taken from the next year.
    ("timeline::proofs::anchor_targets_are_365_or_366_days_apart", "timeline.rs",
     "AnchorDay::Last => days_in_month(y, month)", "AnchorDay::Last => days_in_month(y + 1, month)"),
    ("timeline::proofs::anchor_targets_are_in_their_calendar_year", "timeline.rs",
     "Date::civil(y, month, day)", "Date::civil(y, month, day).add(1)"),
    # "nearest" goes 4 days forward instead of 3 back.
    ("timeline::proofs::pick_weekday_is_the_day_the_rule_describes", "timeline.rs",
     "Rule::Nearest if forward <= 3", "Rule::Nearest if forward <= 4"),
    ("timeline::proofs::the_day_before_week_start_ends_a_week", "date.rs",
     "self.index() as i32 + n", "self.index() as i32 - n"),
    # "nearest" goes back a week too far.
    ("timeline::proofs::picks_a_year_apart_are_364_or_371_days_apart", "timeline.rs",
     "Rule::Nearest => target.add(back)", "Rule::Nearest => target.add(back - 7)"),
    # The two mistakes that ADR-0054 names.
    ("timeline::proofs::search_key_finds_the_date_when_five_years_cover_it", "timeline.rs",
     "[y, y - 1, y + 1, y - 2]", "[y, y - 1, y + 1]"),
    ("timeline::proofs::search_key_finds_the_date_when_five_years_cover_it", "timeline.rs",
     "let (s, e) = bounds(k);\n            s <= date && date < e",
     "let (s, e) = bounds(k);\n            s <= date && date <= e"),
    ("timeline::proofs::every_date_is_in_its_calendar_year", "date.rs",
     "era * 400 + if month <= 2", "era * 400 + if month <= 1"),
    # Weeks are counted from a day after the year's start.
    ("timeline::proofs::week_1_starts_with_the_year_and_ends_before_the_next_week_start", "timeline.rs",
     "start.add(-back)", "start.add(back)"),
    # The last week may end a day after the year.
    ("timeline::proofs::later_weeks_follow_on_and_have_7_days_except_the_last", "timeline.rs",
     "self.origin.add(7 * w as i32).min(self.end)", "self.origin.add(7 * w as i32).min(self.end.add(1))"),
    ("timeline::proofs::seven_days_later_is_the_same_weekday", "date.rs",
     "(self.0 + 3).rem_euclid(7)", "((self.0 + 3) % 7)"),
    # The last day of each week is in the next one.
    ("timeline::proofs::week_of_is_the_only_week_that_contains_the_date", "timeline.rs",
     "self.origin.days_until(date) / 7", "(self.origin.days_until(date) + 1) / 7"),
    # In a short month, the start moves on to that of the next month.
    ("timeline::period_proofs::fiscal_months_start_in_order", "timeline.rs",
     "Date::civil(year, month, len).add(1)", "Date::civil(year, month, day).add(28)"),
    # Every period starts a day late.
    ("timeline::period_proofs::periods_of_months_run_from_one_month_start_to_the_next", "timeline.rs",
     "(at(k - 1), end)", "(at(k - 1).add(1), end)"),
    ("timeline::period_proofs::fiscal_months_start_within_their_calendar_month_or_right_after_it", "timeline.rs",
     "Date::civil(year, month, len).add(1)", "Date::civil(year, month, len).add(2)"),
    # February belongs to the year before.
    ("timeline::period_proofs::every_date_is_within_its_calendar_month", "date.rs",
     "era * 400 + if month <= 2", "era * 400 + if month <= 1"),
    # The first day of each month is in the one before.
    ("timeline::period_proofs::period_of_is_the_fiscal_month_that_contains_the_date", "timeline.rs",
     "if date >= month_start(day, short_month, first + m)",
     "if date > month_start(day, short_month, first + m)"),
    # The months are those of the next year.
    ("timeline::period_proofs::year_in_gives_a_fixed_date_year_its_fiscal_months", "timeline.rs",
     "first: month_index(y, f.month)", "first: month_index(y + 1, f.month)"),
    # The extra week comes after the period that should hold it.
    ("timeline::period_proofs::week_pattern_periods_tile_the_year", "timeline.rs",
     "is_some_and(|e| e <= k)", "is_some_and(|e| e < k)"),
    ("timeline::period_proofs::period_of_is_the_only_week_pattern_period_that_contains_the_date", "timeline.rs",
     "self.weeks_through(mid) > week", "self.weeks_through(mid) >= week"),
    # No year has an extra week.
    ("timeline::period_proofs::year_in_gives_a_371_day_week_based_year_its_extra_week", "timeline.rs",
     "has_extra: start.days_until(end) == 371", "has_extra: start.days_until(end) > 371"),
    # The last period keeps its nominal length.
    ("timeline::period_proofs::stub_year_periods_tile_the_year", "timeline.rs",
     "if k == n { self.end }", "if k > n { self.end }"),
    ("timeline::period_proofs::period_of_is_the_only_stub_year_period_that_contains_the_date", "timeline.rs",
     "grid.add(7 * w as i32) <= date", "grid.add(7 * w as i32) < date"),
    ("timeline::period_proofs::year_in_ends_the_first_stub_period_at_the_anchor", "timeline.rs",
     "start).add(1 - weeks)", "start).add(-weeks)"),
    # Each period ends a day early.
    ("timeline::period_proofs::anchored_periods_tile_the_year", "timeline.rs",
     "Division::Anchored { starts } => (starts[k as usize - 1], starts[k as usize])",
     "Division::Anchored { starts } => (starts[k as usize - 1], starts[k as usize].add(-1))"),
    ("timeline::period_proofs::period_of_is_the_only_anchored_period_that_contains_the_date", "timeline.rs",
     "Division::Anchored { starts } => {\n                starts[..periods as usize].partition_point(|&d| d <= date)",
     "Division::Anchored { starts } => {\n                starts[..periods as usize].partition_point(|&d| d < date)"),
    ("timeline::period_proofs::year_in_starts_the_first_anchored_period_with_the_year", "timeline.rs",
     "let mut out = [start; MAX_ANCHORED + 1]", "let mut out = [start.add(1); MAX_ANCHORED + 1]"),
    # Each quarter starts with the last period of the one before.
    ("timeline::period_proofs::quarters_tile_the_periods_and_quarter_of_period_is_the_only_one_that_contains_it", "timeline.rs",
     "(self.quarter_totals[q - 1] + 1, self.quarter_totals[q])",
     "(self.quarter_totals[q - 1], self.quarter_totals[q])"),
    # The last period of each quarter is in the next one.
    ("timeline::period_proofs::quarters_tile_the_periods_and_quarter_of_period_is_the_only_one_that_contains_it", "timeline.rs",
     "partition_point(|&total| total < k)", "partition_point(|&total| total <= k)"),
    # Each total leaves out its own size.
    ("timeline::period_proofs::running_totals_are_the_sums_of_the_first_sizes", "timeline.rs",
     "*total += n;\n            Some(*total)", "*total += n;\n            Some(*total - n)"),
    # The last listed year is taken for the one before it.
    ("timeline::table_proofs::listed_years_tile_the_table_and_key_of_is_the_only_one_that_contains_the_date",
     "timeline.rs", "b.len() as i32 - 2", "(b.len() as i32 - 3).max(0)"),
    # The first day of each listed year is in the one before.
    ("timeline::table_proofs::listed_years_tile_the_table_and_key_of_is_the_only_one_that_contains_the_date",
     "timeline.rs", "b.partition_point(|&d| d <= date)", "b.partition_point(|&d| d < date)"),
    # Every year gets the periods of the first year in the table.
    ("timeline::table_proofs::year_in_gives_a_year_the_boundaries_from_its_first_day_to_its_end", "timeline.rs",
     "t.boundaries.binary_search(&start).unwrap_or(0)", "0"),
    # Each period ends a day early.
    ("timeline::table_proofs::listed_periods_tile_the_year", "timeline.rs",
     "Division::Table { starts } => (starts[k as usize - 1], starts[k as usize])",
     "Division::Table { starts } => (starts[k as usize - 1], starts[k as usize].add(-1))"),
    ("timeline::table_proofs::period_of_is_the_only_listed_period_that_contains_the_date", "timeline.rs",
     "Division::Table { starts } => {\n                starts[..periods as usize].partition_point(|&d| d <= date)",
     "Division::Table { starts } => {\n                starts[..periods as usize].partition_point(|&d| d < date)"),
    # The old rule keeps the year that starts on the day of the change.
    ("timeline::history_proofs::new_makes_segments_that_tile_time_across_a_change_of_rule", "timeline.rs",
     "rule.key_of(week_start, change.change_point()) - 1", "rule.key_of(week_start, change.change_point())"),
    # The transition ends a day before the new rule starts.
    ("timeline::history_proofs::new_makes_segments_that_tile_time_across_a_transition", "timeline.rs",
     "(t.start, change.from),", "(t.start, change.from.add(-1)),"),
    # Each run of years is counted a year too long.
    ("timeline::history_proofs::new_makes_segments_that_tile_time_across_two_changes_of_rule", "timeline.rs",
     "hi - lo + 1,", "hi - lo + 2,"),
    ("timeline::history_proofs::new_makes_segments_that_tile_time_across_a_change_of_rule_and_then_a_transition", "timeline.rs",
     "(t.start, change.from),", "(t.start, change.from.add(-1)),"),
    ("timeline::history_proofs::new_makes_segments_that_tile_time_across_a_transition_and_then_a_change_of_rule", "timeline.rs",
     "rule.key_of(week_start, change.change_point()) - 1", "rule.key_of(week_start, change.change_point())"),
    # The new rule starts from the start of the transition.
    ("timeline::history_proofs::new_makes_segments_that_tile_time_across_two_transitions", "timeline.rs",
     "rule.key_of(week_start, change.from),", "rule.key_of(week_start, change.change_point()),"),
    # Each segment gets a year too many.
    ("timeline::history_proofs::push_appends_the_segment_and_returns_the_key_after_it", "timeline.rs",
     "let last = Key(first.0 + years - 1);", "let last = Key(first.0 + years);"),
    # The first day of each segment is in the one before it.
    ("timeline::history_proofs::year_at_picks_a_single_segment_exactly_when_it_contains_the_date", "timeline.rs",
     "partition_point(|s| s.start <= date)", "partition_point(|s| s.start < date)"),
    ("timeline::history_proofs::year_at_picks_the_only_one_of_two_segments_that_contains_the_date", "timeline.rs",
     "partition_point(|s| s.start <= date)", "partition_point(|s| s.start < date)"),
    ("timeline::history_proofs::year_at_picks_the_only_one_of_three_segments_that_contains_the_date", "timeline.rs",
     "partition_point(|s| s.start <= date)", "partition_point(|s| s.start < date)"),
    ("timeline::history_proofs::year_at_picks_the_only_one_of_four_segments_that_contains_the_date", "timeline.rs",
     "partition_point(|s| s.start <= date)", "partition_point(|s| s.start < date)"),
    ("timeline::history_proofs::year_at_picks_the_only_one_of_five_segments_that_contains_the_date", "timeline.rs",
     "partition_point(|s| s.start <= date)", "partition_point(|s| s.start < date)"),
    # Every second year repeats the one before it.
    ("timeline::history_proofs::year_in_gives_every_year_of_a_segment_the_bounds_of_its_rule_key", "timeline.rs",
     "let y = first_rule_key + position;", "let y = first_rule_key + position / 2;"),
    # The year before the one that contains the date.
    ("timeline::history_proofs::year_at_returns_the_year_of_the_segment_that_contains_the_date", "timeline.rs",
     "Key(seg.first.0 + rule.key_of(self.week_start, date) - first_rule_key)", "Key(seg.first.0 + (rule.key_of(self.week_start, date) - first_rule_key - 1).max(0))"),
    # A year that starts on 0001-01-02 is left out.
    ("timeline::history_proofs::a_fixed_date_rule_has_every_supported_year", "timeline.rs",
     ">= first_day", "> first_day"),
    # A year that ends on 9999-12-30 is left out.
    ("timeline::history_proofs::a_week_based_rule_has_every_supported_year", "timeline.rs",
     "rule.bounds(week_start, k).1 <= Date::MAX", "rule.bounds(week_start, k).1 < Date::MAX"),
    # The months are counted from the month after the start.
    ("timeline::history_proofs::year_in_counts_the_months_of_a_transition_from_the_month_of_its_start", "timeline.rs",
     "first: month_index(seg.start.year(), seg.start.month())", "first: month_index(seg.start.year(), seg.start.month()) + 1"),
    # Every fiscal month starts a month late.
    ("timeline::history_proofs::a_date_up_to_day_28_starts_the_fiscal_month_of_its_own_month", "timeline.rs",
     "let month = index.rem_euclid(12) as u32 + 1;", "let month = (index + 1).rem_euclid(12) as u32 + 1;"),
    ("timeline::period_proofs::trial_stub_contains", "timeline.rs",
     "grid.add(7 * w as i32) <= date", "grid.add(7 * w as i32) < date"),
    ("timeline::period_proofs::trial_weeks_contains", "timeline.rs",
     "self.weeks_through(mid) > week", "self.weeks_through(mid) >= week"),
    ("timeline::period_proofs::trial_year_in_fixed_date_division", "timeline.rs",
     "first: month_index(y, f.month)", "first: month_index(y + 1, f.month)"),
    ("timeline::period_proofs::trial_year_in_fixed_date_bounds", "timeline.rs",
     "Structure::FixedDate(f) => fixed_bounds(f.month, f.day, f.short_month, y)", "Structure::FixedDate(f) => fixed_bounds(f.month, f.day, f.short_month, y + 1)"),
    ("timeline::period_proofs::trial_year_in_stub_bounds", "timeline.rs",
     "Structure::Stub(s) => fixed_bounds(s.month, s.day, s.short_month, y)", "Structure::Stub(s) => fixed_bounds(s.month, s.day, s.short_month, y + 1)"),
    ("timeline::period_proofs::trial_year_in_stub_grid", "timeline.rs",
     "start).add(1 - weeks)", "start).add(-weeks)"),
    ("timeline::period_proofs::trial_year_in_stub_grid_of_any_anchor", "timeline.rs",
     "start).add(1 - weeks)", "start).add(-weeks)"),
    ("timeline::period_proofs::trial_named_stub_bounds", "timeline.rs",
     "Structure::Stub(s) => fixed_bounds(s.month, s.day, s.short_month, y)", "Structure::Stub(s) => fixed_bounds(s.month, s.day, s.short_month, y + 1)"),
    ("timeline::period_proofs::trial_small_stub_bounds_kissat", "timeline.rs",
     "Structure::Stub(s) => fixed_bounds(s.month, s.day, s.short_month, y)", "Structure::Stub(s) => fixed_bounds(s.month, s.day, s.short_month, y + 1)"),
    ("timeline::period_proofs::trial_small_stub_grid_kissat", "timeline.rs",
     "start).add(1 - weeks)", "start).add(-weeks)"),
]

PROOF = re.compile(r"#\[kani::proof\]\n((?:[ \t]*#\[[^\n]*\]\n)*)[ \t]*fn (\w+)")
# The text of an assertion can run over several lines.
FAILED_ASSERTION = re.compile(
    r'^Failed Checks: (assertion failed(?:(?!^Failed Checks:).)*?)^ *File: "[^"\n]*proofs\.rs", line (\d+)', re.M | re.S)


def failed_assertion(output):
    """The first of the proof's own assertions that Kani found to fail, or None."""
    found = FAILED_ASSERTION.search(output) if "VERIFICATION:- FAILED" in output else None
    return found and f"line {found[2]}: {' '.join(found[1].split())}"


def self_test():
    verdict = "\nVERIFICATION:- FAILED\n"
    in_proof = 'Failed Checks: assertion failed: match rule {\n    _ => x,\n}\n File: "a/date/proofs.rs", line 7, in p\n'
    in_code = 'Failed Checks: attempt to add with overflow\n File: "a/date.rs", line 9, in f\n'
    assert failed_assertion(in_code + in_proof + verdict) == "line 7: assertion failed: match rule { _ => x, }"
    assert failed_assertion(in_code + verdict) is None
    assert failed_assertion(in_code.replace("attempt to", "assertion failed:") + in_code + verdict) is None
    assert failed_assertion("CBMC failed" + verdict + "CBMC timed out.\n") is None
    assert failed_assertion("error: could not compile `fiscalclock`") is None
    assert failed_assertion(in_proof + "\nVERIFICATION:- SUCCESSFUL (encountered one or more panics as expected)\n") is None


def check():
    """What is wrong with the table above, as messages."""
    proofs = set()
    for path in SRC.rglob("*proofs.rs"):
        module = "::".join(path.relative_to(SRC).with_suffix("").parts)
        proofs |= {f"{module}::{name}" for attributes, name in PROOF.findall(path.read_text(encoding="utf-8"))
                   if "should_panic" not in attributes}
    controlled = {proof for proof, *_ in CONTROLS}
    problems = [f"{proof} has no control" for proof in sorted(proofs - controlled) if "::trial_" not in proof]
    problems += [f"{proof} does not exist" for proof in sorted(controlled - proofs)]
    for proof, file, code, _ in CONTROLS:
        found = (SRC / file).read_text(encoding="utf-8").count(code)
        if found != 1:
            problems.append(f"{proof}: {code!r} occurs {found} times in {file}, not once; update the control")
    return problems


def run(proof, file, code, mistake):
    path = SRC / file
    original = path.read_bytes()
    started = time.monotonic()
    try:
        path.write_bytes(original.replace(code.encode(), mistake.encode()))
        output = subprocess.run(
            ["cargo", "kani", "-p", "fiscalclock", "--exact", "--harness", proof, "--output-format=terse",
             "-Z", "unstable-options", "-Z", "stubbing", "--harness-timeout", "160m"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8").stdout
    finally:
        path.write_bytes(original)
    failure = failed_assertion(output)
    print(f"{'PASS' if failure else 'FAIL'} {proof} ({time.monotonic() - started:.0f} s)\n"
          f"  {file}: {code!r} -> {mistake!r}\n  {failure or 'the proof did not fail as it should'}", flush=True)
    if not failure:
        print(output, flush=True)
    return bool(failure)


def main():
    self_test()
    problems = check()
    if problems:
        sys.exit("\n".join(problems))
    if "--check" in sys.argv[1:]:
        return
    names = sys.argv[1:]
    results = [run(*control) for control in CONTROLS if not names or control[0] in names]
    assert results
    print(f"{sum(results)} of {len(results)} controls made their proof fail")
    sys.exit(not all(results))


if __name__ == "__main__":
    main()
