// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
use alloc::string::{String, ToString};
use alloc::vec::Vec;
use core::fmt;

use crate::calendar::{Level, Period};
use crate::date::Date;

/// A stable error code from the catalogue in `spec/api-v1.md`.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
#[non_exhaustive]
pub enum ErrorCode {
    /// The definition is not valid JSON, is not an object, or repeats a key in
    /// some object.
    InvalidJson,
    /// A field the format does not define.
    UnknownField,
    /// A required field is absent.
    MissingField,
    /// A field has the wrong JSON type.
    InvalidType,
    /// A value is outside its allowed set or range.
    InvalidValue,
    /// `spec_version` is not 1.
    UnsupportedSpecVersion,
    /// A reserved part of the format is used.
    UnsupportedFeature,
    /// A subdivision type is not valid inside the year type.
    UnsupportedCombination,
    /// `periods` does not sum to 52, or a `week_pattern` transition's
    /// `periods` does not sum to its number of weeks.
    WeeksSumMismatch,
    /// `quarters` does not sum to the number of periods, which for a
    /// `calendar_months` transition is its number of months, and for a
    /// `table` subdivision the number of listed periods in each fiscal year.
    QuartersSumMismatch,
    /// A week-based year has no `extra_week`.
    ExtraWeekMissing,
    /// `extra_week.period` names a period the year does not have.
    ExtraWeekOutOfRange,
    /// `start.day` is 29–31 and `short_month` is absent.
    ShortMonthPolicyMissing,
    /// `month_start_day` differs from `year.start.day`, a transition's
    /// subdivision does not fit its dates, or a `table` subdivision does not
    /// tile the fiscal years of its `year` block.
    SubdivisionYearMismatch,
    /// An entry of a `table`'s `boundaries` is on or before the one before it.
    TableNotIncreasing,
    /// `subdivision.stub` is used outside a `fixed_date` year.
    StubWithoutFixedYear,
    /// A stub period is empty, or differs from its nominal length in
    /// `periods` by seven days or more, in some fiscal year.
    StubOutOfBounds,
    /// An `anchored` subdivision's last period does not end with its fiscal
    /// year, or one of its periods is empty, in some fiscal year.
    RuleConflict,
    /// `format` of a fiscal year that no era of the scheme labels.
    EraNotDefined,
    /// A history entry's change point is on or before the previous entry's `from`.
    ExceptionsOverlap,
    /// A history entry's change point is not the first day of a fiscal year
    /// under the previous rule, or its `from` is not under its own rule.
    ChangeNotOnBoundary,
    /// `naming.default` is not a scheme name.
    DefaultSchemeMissing,
    /// A template is malformed.
    InvalidTemplate,
    /// A two-digit year template has no `century_pivot`.
    CenturyPivotMissing,
    /// A scheme gives two fiscal years the same number, skips a number
    /// between two fiscal years of one regime, or does not increase the
    /// number across a change of rule.
    YearNumberCollision,
    /// A `majority` scheme meets a fiscal year in which no calendar year holds
    /// more than half of the days.
    MajorityTie,
    /// A date argument is not a valid `YYYY-MM-DD` civil date.
    InvalidDate,
    /// A binding received a timestamp where a date was expected.
    TimestampRejected,
    /// An argument is missing, of the wrong type or out of its allowed range.
    InvalidArgument,
    /// The fiscal year involved is outside the supported range.
    OutOfRange,
    /// No period has those coordinates.
    PeriodNotFound,
    /// The requested level does not nest inside the period.
    LevelNotNested,
    /// No scheme has that name.
    SchemeNotFound,
    /// The scheme has no template for the period's level.
    TemplateMissing,
    /// No template matches the label.
    LabelNotRecognised,
    /// More than one period matches the label.
    AmbiguousLabel,
    /// The C ABI caught an unwinding panic.
    Internal,
}

impl ErrorCode {
    /// The upper-snake-case code, such as `"WEEKS_SUM_MISMATCH"`.
    pub const fn as_str(self) -> &'static str {
        match self {
            ErrorCode::InvalidJson => "INVALID_JSON",
            ErrorCode::UnknownField => "UNKNOWN_FIELD",
            ErrorCode::MissingField => "MISSING_FIELD",
            ErrorCode::InvalidType => "INVALID_TYPE",
            ErrorCode::InvalidValue => "INVALID_VALUE",
            ErrorCode::UnsupportedSpecVersion => "UNSUPPORTED_SPEC_VERSION",
            ErrorCode::UnsupportedFeature => "UNSUPPORTED_FEATURE",
            ErrorCode::UnsupportedCombination => "UNSUPPORTED_COMBINATION",
            ErrorCode::WeeksSumMismatch => "WEEKS_SUM_MISMATCH",
            ErrorCode::QuartersSumMismatch => "QUARTERS_SUM_MISMATCH",
            ErrorCode::ExtraWeekMissing => "EXTRA_WEEK_MISSING",
            ErrorCode::ExtraWeekOutOfRange => "EXTRA_WEEK_OUT_OF_RANGE",
            ErrorCode::ShortMonthPolicyMissing => "SHORT_MONTH_POLICY_MISSING",
            ErrorCode::SubdivisionYearMismatch => "SUBDIVISION_YEAR_MISMATCH",
            ErrorCode::TableNotIncreasing => "TABLE_NOT_INCREASING",
            ErrorCode::StubWithoutFixedYear => "STUB_WITHOUT_FIXED_YEAR",
            ErrorCode::StubOutOfBounds => "STUB_OUT_OF_BOUNDS",
            ErrorCode::RuleConflict => "RULE_CONFLICT",
            ErrorCode::EraNotDefined => "ERA_NOT_DEFINED",
            ErrorCode::ExceptionsOverlap => "EXCEPTIONS_OVERLAP",
            ErrorCode::ChangeNotOnBoundary => "CHANGE_NOT_ON_BOUNDARY",
            ErrorCode::DefaultSchemeMissing => "DEFAULT_SCHEME_MISSING",
            ErrorCode::InvalidTemplate => "INVALID_TEMPLATE",
            ErrorCode::CenturyPivotMissing => "CENTURY_PIVOT_MISSING",
            ErrorCode::YearNumberCollision => "YEAR_NUMBER_COLLISION",
            ErrorCode::MajorityTie => "MAJORITY_TIE",
            ErrorCode::InvalidDate => "INVALID_DATE",
            ErrorCode::TimestampRejected => "TIMESTAMP_REJECTED",
            ErrorCode::InvalidArgument => "INVALID_ARGUMENT",
            ErrorCode::OutOfRange => "OUT_OF_RANGE",
            ErrorCode::PeriodNotFound => "PERIOD_NOT_FOUND",
            ErrorCode::LevelNotNested => "LEVEL_NOT_NESTED",
            ErrorCode::SchemeNotFound => "SCHEME_NOT_FOUND",
            ErrorCode::TemplateMissing => "TEMPLATE_MISSING",
            ErrorCode::LabelNotRecognised => "LABEL_NOT_RECOGNISED",
            ErrorCode::AmbiguousLabel => "AMBIGUOUS_LABEL",
            ErrorCode::Internal => "INTERNAL",
        }
    }
}

impl fmt::Display for ErrorCode {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(self.as_str())
    }
}

/// One period a label could denote, reported by [`ErrorCode::AmbiguousLabel`].
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Candidate {
    /// The period, with its year under the default scheme.
    pub period: Period,
    /// The scheme whose template matched.
    pub scheme: String,
    /// The level of the template that matched.
    pub level: Level,
}

/// Structured details attached to some errors.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Details {
    /// The periods an ambiguous label could denote, ordered by start date,
    /// then scheme name, then level.
    Candidates(Vec<Candidate>),
    /// Up to five affected years of a numbering error. For
    /// [`ErrorCode::YearNumberCollision`] these are the year numbers given
    /// twice or skipped, including the scheme's `offset`; for a pair of years
    /// across a change of rule, the later year's number. For
    /// [`ErrorCode::MajorityTie`] they are the calendar years in which a tied
    /// fiscal year starts, without the offset.
    Years(Vec<i64>),
    /// Every fiscal year in which the rules of an `anchored` subdivision
    /// conflict ([`ErrorCode::RuleConflict`]), ordered by start date.
    Conflicts(Vec<RuleConflict>),
}

/// One fiscal year in which an `anchored` subdivision's period anchors and
/// its year anchor disagree.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct RuleConflict {
    /// The fiscal year's first day under the year anchor.
    pub start: Date,
    /// The day after the fiscal year's last day under the year anchor.
    pub end_exclusive: Date,
    /// The day after the last period's last day under the period anchors;
    /// `None` when that day would be after 9999-12-31.
    pub subdivision_end_exclusive: Option<Date>,
}

/// A structured error: a stable code, the JSON path it concerns, and text for people.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Error {
    /// The stable code.
    pub code: ErrorCode,
    /// Dotted JSON path with `[i]` indexes, or the argument name; empty for the whole input.
    pub path: String,
    /// What went wrong. Do not match on the wording.
    pub message: String,
    /// How to fix it, when there is a useful suggestion.
    pub hint: Option<String>,
    /// Structured details, for the codes that carry them.
    pub details: Option<Details>,
}

impl Error {
    pub(crate) fn new(
        code: ErrorCode,
        path: impl Into<String>,
        message: impl Into<String>,
    ) -> Error {
        Error {
            code,
            path: path.into(),
            message: message.into(),
            hint: None,
            details: None,
        }
    }

    pub(crate) fn hint(mut self, hint: impl ToString) -> Error {
        self.hint = Some(hint.to_string());
        self
    }
}

impl fmt::Display for Error {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        if self.path.is_empty() {
            write!(f, "{}: {}", self.code, self.message)
        } else {
            write!(f, "{} at {}: {}", self.code, self.path, self.message)
        }
    }
}

impl core::error::Error for Error {}

/// Every error found while validating a definition, sorted by path and then code.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Errors(Vec<Error>);

impl Errors {
    pub(crate) fn sorted(mut errors: Vec<Error>) -> Errors {
        errors.sort_by(|a, b| {
            a.path
                .cmp(&b.path)
                .then_with(|| a.code.as_str().cmp(b.code.as_str()))
        });
        Errors(errors)
    }

    /// The errors as a slice.
    pub fn as_slice(&self) -> &[Error] {
        &self.0
    }

    /// The errors as an owned vector.
    pub fn into_vec(self) -> Vec<Error> {
        self.0
    }
}

impl From<Error> for Errors {
    fn from(e: Error) -> Errors {
        Errors(alloc::vec![e])
    }
}

impl fmt::Display for Errors {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        for (i, e) in self.0.iter().enumerate() {
            if i > 0 {
                f.write_str("; ")?;
            }
            write!(f, "{e}")?;
        }
        Ok(())
    }
}

impl core::error::Error for Errors {}

#[cfg(test)]
mod tests {
    use alloc::string::ToString;
    use alloc::vec;

    use super::*;

    #[test]
    fn display_shows_code_path_and_message() {
        assert_eq!(ErrorCode::OutOfRange.to_string(), "OUT_OF_RANGE");
        let at = Error::new(ErrorCode::InvalidArgument, "date", "a message");
        let bare = Error::new(ErrorCode::InvalidArgument, "", "another");
        assert_eq!(at.to_string(), "INVALID_ARGUMENT at date: a message");
        assert_eq!(bare.to_string(), "INVALID_ARGUMENT: another");
        assert_eq!(
            Errors::from(at.clone()).to_string(),
            "INVALID_ARGUMENT at date: a message"
        );
        assert_eq!(
            Errors(vec![at, bare]).to_string(),
            "INVALID_ARGUMENT at date: a message; INVALID_ARGUMENT: another"
        );
    }
}
