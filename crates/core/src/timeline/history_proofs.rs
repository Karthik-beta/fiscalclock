// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! Kani proofs of the sequence of fiscal years across `exceptions.history` (K7
//! of ADR-0054), for up to two entries, each with or without a transition. Run
//! by `.github/workflows/kani.yml`.
//!
//! One proof of the whole property ran out of memory, so it is in parts:
//!
//! 1. `Timeline::new` makes segments that follow on from each other in dates and
//!    in keys, from the first day of the first rule to the last of the last one.
//!    Each segment starts and ends with a year of its own rule, or is a
//!    transition (the `new_…` proofs).
//! 2. `year_at` picks the only segment that contains the date.
//! 3. In a segment of a rule, `year_in` gives each key the year of its rule key,
//!    and `year_at` returns the one that contains the date.
//!
//! By 1, the segments tile time. The years of a segment are the rule's years
//! from its first rule key to its last, by 3, and a rule's years follow on from
//! each other (K1 to K3 and K6), so they tile the segment. By 2 and 3, `year_at`
//! returns the only year that contains the date. That the parts give the whole is
//! argued, not proved.
//!
//! The rules in these proofs are tables. `Timeline::new` asks a rule only for
//! `bounds`, `key_of` and, for the calendar's first and last years, `key_range`.
//! For `fixed_date` and `week_based` rules, the proofs in `proofs.rs` show that
//! `bounds` tile time and that `key_of` finds the year that contains a date, and
//! the `…_has_every_supported_year` proofs here cover the first and last years.
//! That histories of such rules tile time too is also argued.

use alloc::vec;

use super::period_proofs::*;
use super::proofs::*;
use super::*;
use crate::definition::{Change, FixedDate, Transition, WeekBased};

/// Any rule with two listed years of one period each. Two years let a change
/// fall on the first, the middle and the last boundary.
fn any_table() -> Structure {
    let dates: [Date; 3] = core::array::from_fn(|_| any_day());
    kani::assume(Date::civil(1, 1, 2) <= dates[0] && dates[2] <= Date::MAX);
    kani::assume(dates[0] < dates[1] && dates[1] < dates[2]);
    Structure::Tabled(Tabled {
        year: YearRule::Table(Vec::from(dates)),
        boundaries: Vec::from(dates),
        quarters: Vec::new(),
    })
}

/// Any entry that `cross_block_errors` accepts after a regime of `previous`
/// that began on `previous_from`: the change falls after that day and on a
/// boundary of `previous`, and `from` on the first day of a year of its own.
fn any_change(
    previous: &Structure,
    previous_from: Option<Date>,
    week_start: Weekday,
    with_transition: bool,
) -> Change {
    let (from, start) = (any_day(), any_day());
    let transition = with_transition.then(|| Transition {
        start,
        subdivision: TransitionSubdivision::WeekPattern {
            periods: Vec::new(),
            quarters: Vec::new(),
        },
    });
    kani::assume(!with_transition || start < from);
    let change = Change {
        from,
        transition,
        structure: any_table(),
    };
    let point = change.change_point();
    kani::assume(previous_from.is_none_or(|p| p < point));
    if let Some((first, end)) = previous.table_range() {
        kani::assume(first <= point && point <= end);
    }
    kani::assume(previous.off_boundary(week_start, point).is_none());
    if let Some((first, end)) = change.structure.table_range() {
        kani::assume(first <= from && from < end);
    }
    kani::assume(change.structure.off_boundary(week_start, from).is_none());
    change
}

fn definition(structure: Structure, history: Vec<Change>, week_start: Weekday) -> Definition {
    Definition {
        structure,
        history,
        week_start,
        schemes: Vec::new(),
        default_scheme: 0,
    }
}

// What `Timeline::new` calls and these proofs leave out of the model, to fit in
// memory. Those named `no_…` panic, so a proof fails if its input can reach them.

fn no_fixed_bounds(_: u32, _: u32, _: Option<ShortMonth>, _: i32) -> (Date, Date) {
    unreachable!()
}

fn no_week_bounds(_: (Edge, u32, AnchorDay, Rule), _: Weekday, _: i32) -> (Date, Date) {
    unreachable!()
}

fn no_key_of(_: &Structure, _: Weekday, _: Date) -> i32 {
    unreachable!()
}

fn no_stub_anchor(_: &StubYear, _: Weekday, _: Date) -> Date {
    unreachable!()
}

fn no_anchored_starts(_: &AnchoredYear, _: Weekday, _: Date) -> [Date; MAX_ANCHORED + 1] {
    unreachable!()
}

/// `year_in` without its dates and periods, to see which year `year_at` asks for.
fn only_segment_and_key(timeline: &Timeline, i: usize, key: Key) -> FiscalYear<'_> {
    FiscalYear {
        key,
        segment: i,
        position: 0,
        source: timeline.segments[0].source,
        start: Date::MIN,
        end: Date::MIN,
        origin: Date::MIN,
        quarter_totals: &[0],
        division: Division::Table { starts: &[] },
        special: 0,
    }
}

/// A copy of the years of `any_table`, which is all that is read of the copy.
fn copy_table(rule: &Structure) -> Structure {
    let Structure::Tabled(Tabled {
        year: YearRule::Table(b),
        ..
    }) = rule
    else {
        unreachable!()
    };
    assert!(b.len() == 3);
    Structure::Tabled(Tabled {
        year: YearRule::Table(vec![b[0], b[1], b[2]]),
        boundaries: Vec::new(),
        quarters: Vec::new(),
    })
}

/// `Timeline::push` without the list: it checks that the segment follows on from
/// the ones before it, and keeps them all as one run in a single segment. The
/// list would take more memory than there is. `push` has its own proof below.
fn check_and_join(
    timeline: &mut Timeline,
    first: Key,
    source: Source,
    shape: Shape,
    (start, end): (Date, Date),
    years: i32,
) -> Key {
    assert!(years >= 1 && start < end);
    let last = Key(first.0 + years - 1);
    if let Shape::Rule {
        rule,
        first_rule_key: lo,
    } = &shape
    {
        // Both rule keys are of listed years, and the segment is those years.
        let hi = lo + years - 1;
        assert!(0 <= *lo && hi <= 1);
        assert!(start == rule.bounds(timeline.week_start, *lo).0);
        assert!(end == rule.bounds(timeline.week_start, hi).1);
    } else {
        assert!(years == 1);
    }
    let run = match timeline.segments.first() {
        Some(run) => {
            assert!(run.end == start && run.last.0 + 1 == first.0);
            (run.first, run.start)
        }
        None => (first, start),
    };
    let joined = vec![Segment {
        source,
        first: run.0,
        last,
        start: run.1,
        end,
        shape: Shape::Transition(TransitionSubdivision::WeekPattern {
            periods: Vec::new(),
            quarters: Vec::new(),
        }),
        totals: Totals {
            quarters: Vec::new(),
            weeks: Vec::new(),
        },
    }];
    core::mem::forget(shape);
    core::mem::forget(core::mem::replace(&mut timeline.segments, joined));
    Key(last.0 + 1)
}

/// Part 1, for any history with these transitions.
fn check_new<const N: usize>(transitions: [bool; N]) {
    let week_start = any_weekday();
    let top = any_table();
    let first_day = top.table_range().map(|(first, _)| first);
    let mut history: Vec<Change> = Vec::with_capacity(N);
    for with_transition in transitions {
        let change = match history.last() {
            None => any_change(&top, None, week_start, with_transition),
            Some(c) => any_change(&c.structure, Some(c.from), week_start, with_transition),
        };
        history.push(change);
    }
    let last_end = history[N - 1].structure.table_range().map(|(_, end)| end);
    let def = definition(top, history, week_start);
    let timeline = Timeline::new(&def);
    let run = &timeline.segments[0];
    assert!(Some(run.start) == first_day && Some(run.end) == last_end);
    core::mem::forget((timeline, def));
}

/// The same for one entry, with the entry built in place.
fn check_new_with_one_entry(with_transition: bool) {
    let week_start = any_weekday();
    let top = any_table();
    let change = any_change(&top, None, week_start, with_transition);
    let first_day = top.table_range().map(|(first, _)| first);
    let last_end = change.structure.table_range().map(|(_, end)| end);
    let def = definition(top, vec![change], week_start);
    let timeline = Timeline::new(&def);
    let run = &timeline.segments[0];
    assert!(Some(run.start) == first_day && Some(run.end) == last_end);
    core::mem::forget((timeline, def));
}

#[kani::proof]
#[kani::unwind(5)]
#[kani::stub(fixed_bounds, no_fixed_bounds)]
#[kani::stub(week_bounds, no_week_bounds)]
#[kani::stub(Timeline::push, check_and_join)]
#[kani::stub(<Structure as core::clone::Clone>::clone, copy_table)]
fn new_makes_segments_that_tile_time_across_a_change_of_rule() {
    check_new_with_one_entry(false);
}

#[kani::proof]
#[kani::unwind(5)]
#[kani::stub(fixed_bounds, no_fixed_bounds)]
#[kani::stub(week_bounds, no_week_bounds)]
#[kani::stub(Timeline::push, check_and_join)]
#[kani::stub(<Structure as core::clone::Clone>::clone, copy_table)]
fn new_makes_segments_that_tile_time_across_a_transition() {
    check_new_with_one_entry(true);
}

#[kani::proof]
#[kani::unwind(5)]
#[kani::stub(fixed_bounds, no_fixed_bounds)]
#[kani::stub(week_bounds, no_week_bounds)]
#[kani::stub(Timeline::push, check_and_join)]
#[kani::stub(<Structure as core::clone::Clone>::clone, copy_table)]
fn new_makes_segments_that_tile_time_across_two_changes_of_rule() {
    check_new([false, false]);
}

#[kani::proof]
#[kani::unwind(5)]
#[kani::stub(fixed_bounds, no_fixed_bounds)]
#[kani::stub(week_bounds, no_week_bounds)]
#[kani::stub(Timeline::push, check_and_join)]
#[kani::stub(<Structure as core::clone::Clone>::clone, copy_table)]
fn new_makes_segments_that_tile_time_across_a_change_of_rule_and_then_a_transition() {
    check_new([false, true]);
}

#[kani::proof]
#[kani::unwind(5)]
#[kani::stub(fixed_bounds, no_fixed_bounds)]
#[kani::stub(week_bounds, no_week_bounds)]
#[kani::stub(Timeline::push, check_and_join)]
#[kani::stub(<Structure as core::clone::Clone>::clone, copy_table)]
fn new_makes_segments_that_tile_time_across_a_transition_and_then_a_change_of_rule() {
    check_new([true, false]);
}

#[kani::proof]
#[kani::unwind(5)]
#[kani::stub(fixed_bounds, no_fixed_bounds)]
#[kani::stub(week_bounds, no_week_bounds)]
#[kani::stub(Timeline::push, check_and_join)]
#[kani::stub(<Structure as core::clone::Clone>::clone, copy_table)]
fn new_makes_segments_that_tile_time_across_two_transitions() {
    check_new([true, true]);
}

#[kani::proof]
#[kani::unwind(5)]
#[kani::solver(kissat)]
#[kani::stub(fixed_bounds, no_fixed_bounds)]
#[kani::stub(week_bounds, no_week_bounds)]
#[kani::stub(Timeline::push, check_and_join)]
#[kani::stub(<Structure as core::clone::Clone>::clone, copy_table)]
fn trial_new_change_kissat() {
    check_new_with_one_entry(false);
}

#[kani::proof]
#[kani::unwind(5)]
#[kani::solver(kissat)]
#[kani::stub(fixed_bounds, no_fixed_bounds)]
#[kani::stub(week_bounds, no_week_bounds)]
#[kani::stub(Timeline::push, check_and_join)]
#[kani::stub(<Structure as core::clone::Clone>::clone, copy_table)]
fn trial_new_transition_kissat() {
    check_new_with_one_entry(true);
}

#[kani::proof]
#[kani::unwind(4)]
fn push_appends_the_segment_and_returns_the_key_after_it() {
    let mut timeline = Timeline {
        week_start: any_weekday(),
        segments: Vec::with_capacity(2),
    };
    let mut first = Key(any_key());
    for i in 0..2 {
        let (start, end) = any_year_dates();
        let years: i32 = kani::any_where(|n| (1..=10_010).contains(n));
        let shape = Shape::Transition(TransitionSubdivision::WeekPattern {
            periods: Vec::new(),
            quarters: Vec::new(),
        });
        let next = timeline.push(first, Source::Transition(i), shape, (start, end), years);
        assert!(timeline.segments.len() == i + 1);
        let segment = &timeline.segments[i];
        assert!((segment.start, segment.end) == (start, end));
        assert!(segment.first == first && segment.last.0 == first.0 + years - 1);
        assert!(segment.source == Source::Transition(i) && next.0 == segment.last.0 + 1);
        first = next;
    }
    core::mem::forget(timeline);
}

/// Part 2: `N` segments that follow on from each other. `year_at` looks for the
/// segment by its dates alone, so each one is a transition here, the shape whose
/// one year is the whole segment.
fn check_year_at_finds_the_segment<const N: usize>() {
    let mut dates = [Date::MIN; 6];
    for i in 0..=N {
        dates[i] = any_day();
        kani::assume(i == 0 || dates[i - 1] < dates[i]);
    }
    let first = any_key();
    let mut segments = Vec::with_capacity(N);
    for i in 0..N {
        let key = Key(first + i as i32);
        segments.push(Segment {
            source: Source::Transition(i),
            first: key,
            last: key,
            start: dates[i],
            end: dates[i + 1],
            shape: Shape::Transition(TransitionSubdivision::WeekPattern {
                periods: Vec::new(),
                quarters: Vec::new(),
            }),
            totals: Totals {
                quarters: Vec::new(),
                weeks: Vec::new(),
            },
        });
    }
    let timeline = Timeline {
        week_start: any_weekday(),
        segments,
    };
    let date = any_day();
    let i: usize = kani::any_where(|i| *i < N);
    let contains = dates[i] <= date && date < dates[i + 1];
    match timeline.year_at(date) {
        Some(fy) => {
            assert!((fy.segment == i) == contains);
            assert!(fy.segment < N && fy.key == Key(first + fy.segment as i32));
        }
        None => assert!(date < dates[0] || dates[N] <= date),
    }
    core::mem::forget(timeline);
}

/// Any key of a first year: the first rule key of a calendar is -3 or more, and
/// each year adds 1.
fn any_key() -> i32 {
    kani::any_where(|k| (-3..=20_000).contains(k))
}

// Two entries, each with a transition, make at most five segments.

#[kani::proof]
#[kani::unwind(4)]
#[kani::stub(Structure::key_of, no_key_of)]
#[kani::stub(Timeline::year_in, only_segment_and_key)]
fn year_at_picks_a_single_segment_exactly_when_it_contains_the_date() {
    check_year_at_finds_the_segment::<1>();
}

#[kani::proof]
#[kani::unwind(5)]
#[kani::stub(Structure::key_of, no_key_of)]
#[kani::stub(Timeline::year_in, only_segment_and_key)]
fn year_at_picks_the_only_one_of_two_segments_that_contains_the_date() {
    check_year_at_finds_the_segment::<2>();
}

#[kani::proof]
#[kani::unwind(6)]
#[kani::stub(Structure::key_of, no_key_of)]
#[kani::stub(Timeline::year_in, only_segment_and_key)]
fn year_at_picks_the_only_one_of_three_segments_that_contains_the_date() {
    check_year_at_finds_the_segment::<3>();
}

#[kani::proof]
#[kani::unwind(7)]
#[kani::stub(Structure::key_of, no_key_of)]
#[kani::stub(Timeline::year_in, only_segment_and_key)]
fn year_at_picks_the_only_one_of_four_segments_that_contains_the_date() {
    check_year_at_finds_the_segment::<4>();
}

#[kani::proof]
#[kani::unwind(8)]
#[kani::stub(Structure::key_of, no_key_of)]
#[kani::stub(Timeline::year_in, only_segment_and_key)]
fn year_at_picks_the_only_one_of_five_segments_that_contains_the_date() {
    check_year_at_finds_the_segment::<5>();
}

/// Part 3: a segment of any consecutive years of a table of up to `N - 1` years.
fn with_segment_of_a_table<const N: usize>(check: impl Fn(&Timeline, &[Date], i32)) {
    let dates: [Date; N] = core::array::from_fn(|_| any_day());
    for i in 1..N {
        kani::assume(dates[i - 1] < dates[i]);
    }
    let years = N as i32 - 1;
    let lo: i32 = kani::any_where(|y| (0..years).contains(y));
    let hi: i32 = kani::any_where(|y| (lo..years).contains(y));
    let first = any_key();
    let rule = Structure::Tabled(Tabled {
        year: YearRule::Table(Vec::from(dates)),
        boundaries: Vec::from(dates),
        quarters: Vec::new(),
    });
    let shape = Shape::Rule {
        rule,
        first_rule_key: lo,
    };
    let bounds = (dates[lo as usize], dates[hi as usize + 1]);
    let mut timeline = one_year(shape, bounds, 1, any_weekday());
    timeline.segments[0].first = Key(first);
    timeline.segments[0].last = Key(first + hi - lo);
    check(&timeline, &dates, lo);
    core::mem::forget(timeline);
}

/// `year_in` gives key `first + n` the bounds of rule key `lo + n`.
fn check_year_in_segment(timeline: &Timeline, dates: &[Date], lo: i32) {
    let (first, last) = (timeline.segments[0].first.0, timeline.segments[0].last.0);
    let key: i32 = kani::any_where(|k| (first..=last).contains(k));
    let fy = timeline.year_in(0, Key(key));
    let y = (lo + key - first) as usize;
    assert!((fy.start, fy.end) == (dates[y], dates[y + 1]));
    assert!(fy.key == Key(key) && fy.position == key - first);
}

/// `year_at` asks `year_in` for the key whose rule key `lo + n` is the listed year
/// that contains the date, or returns `None` for a date outside the segment.
fn check_year_at_segment(timeline: &Timeline, dates: &[Date], lo: i32) {
    let segment = &timeline.segments[0];
    let date = any_day();
    match timeline.year_at(date) {
        Some(fy) => {
            assert!(segment.first <= fy.key && fy.key <= segment.last);
            let y = (lo + fy.key.0 - segment.first.0) as usize;
            assert!(dates[y] <= date && date < dates[y + 1]);
        }
        None => assert!(date < segment.start || segment.end <= date),
    }
}

#[kani::proof]
#[kani::unwind(28)]
#[kani::stub(fixed_bounds, no_fixed_bounds)]
#[kani::stub(week_bounds, no_week_bounds)]
#[kani::stub(stub_anchor, no_stub_anchor)]
#[kani::stub(anchored_starts, no_anchored_starts)]
fn year_in_gives_every_year_of_a_segment_the_bounds_of_its_rule_key() {
    with_segment_of_a_table::<27>(check_year_in_segment);
}

#[kani::proof]
#[kani::unwind(28)]
#[kani::stub(fixed_bounds, no_fixed_bounds)]
#[kani::stub(week_bounds, no_week_bounds)]
#[kani::stub(Timeline::year_in, only_segment_and_key)]
fn year_at_returns_the_year_of_the_segment_that_contains_the_date() {
    with_segment_of_a_table::<27>(check_year_at_segment);
}

#[kani::proof]
#[kani::unwind(10)]
fn trial_year_in_segment_of_8_years() {
    with_segment_of_a_table::<9>(check_year_in_segment);
}

#[kani::proof]
#[kani::unwind(10)]
#[kani::stub(Timeline::year_in, only_segment_and_key)]
fn trial_year_at_segment_of_8_years() {
    with_segment_of_a_table::<9>(check_year_at_segment);
}

/// Without a history, a rule's years run from the first that starts on or
/// after 0001-01-02 to the last that ends by 9999-12-30.
fn check_supported_years(rule: Structure) {
    let week_start = any_weekday();
    let def = definition(rule, Vec::new(), week_start);
    let timeline = Timeline::new(&def);
    assert!(timeline.segments().len() == 1);
    let segment = &timeline.segments()[0];
    let lo = segment.first.0;
    let hi = segment.last.0;
    assert!(lo < hi);
    let bounds = |y| def.structure.bounds(week_start, y);
    let first_day = Date::civil(1, 1, 2);
    assert!(bounds(lo - 1).0 < first_day && first_day <= bounds(lo).0);
    assert!(bounds(hi).1 <= Date::MAX && Date::MAX < bounds(hi + 1).1);
    assert!(segment.start == bounds(lo).0 && segment.end == bounds(hi).1);
    core::mem::forget((timeline, def));
}

#[kani::proof]
#[kani::unwind(12)]
fn a_fixed_date_rule_has_every_supported_year() {
    let (month, day, short_month) = any_fixed_start();
    check_supported_years(Structure::FixedDate(FixedDate {
        month,
        day,
        short_month,
        quarters: vec![12],
        special_periods: 0,
    }));
}

#[kani::proof]
#[kani::unwind(12)]
fn a_week_based_rule_has_every_supported_year() {
    check_supported_years(Structure::WeekBased(WeekBased {
        edge: any_edge(),
        month: any_month(),
        day: any_anchor_day(),
        rule: any_rule(),
        periods: vec![52],
        quarters: vec![1],
        extra_period: 1,
        special_periods: 0,
    }));
}

// A transition is one year from its `start` to the entry's `from`. The period
// proofs cover it: validation makes both days the `month_start_day` of
// `calendar_months`, and the year of a `week_pattern` as long as its weeks.
//
// For `calendar_months` those proofs take a year that starts with fiscal month
// `first` and ends where month `first + n` starts. `year_in` makes `first` the
// month of `start`, and `n`, the sum of `quarters`, is the number of months from
// `start` to `from`, so month `first + n` is the month of `from`. A date whose day
// is `month_start_day` is the start of the fiscal month of its own month.

fn with_transition_of_months(check: impl Fn(&FiscalYear<'_>, (Date, Date), i32)) {
    let (start, from) = any_year_dates();
    let day = start.day();
    kani::assume(day <= 28 && from.day() == day);
    let months = month_index(from.year(), from.month()) - month_index(start.year(), start.month());
    let shape = Shape::Transition(TransitionSubdivision::CalendarMonths {
        month_start_day: day,
        quarters: Vec::new(),
    });
    let timeline = one_year(shape, (start, from), months as u32, Weekday::Monday);
    check(&timeline.year_in(0, Key(0)), (start, from), months);
    core::mem::forget(timeline);
}

#[kani::proof]
#[kani::unwind(14)]
#[kani::stub(fixed_bounds, no_fixed_bounds)]
#[kani::stub(week_bounds, no_week_bounds)]
#[kani::stub(stub_anchor, no_stub_anchor)]
#[kani::stub(anchored_starts, no_anchored_starts)]
fn year_in_counts_the_months_of_a_transition_from_the_month_of_its_start() {
    with_transition_of_months(|fy, (start, from), _| {
        let Division::Months {
            first,
            day,
            short_month,
        } = fy.division
        else {
            panic!("not fiscal months");
        };
        assert!(first == month_index(start.year(), start.month()));
        assert!(day == start.day() && short_month.is_none());
        assert!((fy.start, fy.end) == (start, from));
    });
}

#[kani::proof]
fn a_date_up_to_day_28_starts_the_fiscal_month_of_its_own_month() {
    let date = any_day();
    kani::assume(date.day() <= 28);
    let index = month_index(date.year(), date.month());
    assert!(month_start(date.day(), None, index) == date);
}

#[kani::proof]
#[kani::unwind(14)]
#[kani::solver(kissat)]
fn trial_year_in_transition_months_kissat() {
    with_transition_of_months(|fy, (start, from), months| {
        let Division::Months {
            first,
            day,
            short_month,
        } = fy.division
        else {
            panic!("not fiscal months");
        };
        assert!(months >= 1 && day == start.day() && short_month.is_none());
        assert!((fy.start, fy.end) == (start, from));
        assert!(fy.start == month_start(day, None, first));
        assert!(fy.end == month_start(day, None, first + months));
    });
}
