// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0

package fiscalclock

import (
	"bufio"
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"reflect"
	"regexp"
	"slices"
	"strconv"
	"strings"
	"sync"
	"testing"
	"time"
)

// The structure of the NRF 4-5-4 calendar, as in the other suites.
const definition = `{"spec_version": 1,
 "year": {"type": "week_based", "anchor": {"edge": "end", "month": 1, "day": "last", "rule": "nearest"}},
 "week": {"starts_on": "sunday", "numbering": "contains_start"},
 "subdivision": {"type": "week_pattern", "periods": [4, 5, 4, 4, 5, 4, 4, 5, 4, 4, 5, 4],
                 "quarters": [3, 3, 3, 3], "extra_week": {"period": 12}},
 "naming": {"default": "fy", "schemes": {"fy": {"year_number": "start",
            "templates": {"year": "FY{yyyy}", "quarter": "Q{q} FY{yyyy}"}}}}}`

func calendar(t *testing.T) *Calendar {
	t.Helper()
	return must(NewCalendar(definition))(t)
}

// must returns the value, or fails the test on an error.
func must[T any](value T, err error) func(*testing.T) T {
	return func(t *testing.T) T {
		t.Helper()
		if err != nil {
			t.Fatal(err)
		}
		return value
	}
}

func equal(t *testing.T, got, want any) {
	t.Helper()
	if !reflect.DeepEqual(got, want) {
		t.Errorf("got %v, want %v", got, want)
	}
}

func fails(t *testing.T, err error, code ErrorCode, path string) *Error {
	t.Helper()
	var first *Error
	if !errors.As(err, &first) {
		t.Fatalf("got the error %v, want %s at %q", err, code, path)
	}
	if first.Code != code || first.Path != path {
		t.Errorf("got %s at %q, want %s at %q", first.Code, first.Path, code, path)
	}
	return first
}

func TestOperations(t *testing.T) {
	cal := calendar(t)

	fy := must(cal.Period(PeriodRef{Level: LevelYear, Year: 2023}))(t)
	equal(t, []Date{fy.Start, fy.EndExclusive, fy.LastDay}, []Date{"2023-01-29", "2024-02-04", "2024-02-03"})
	equal(t, []int{fy.Days, *fy.Weeks}, []int{371, 53})
	equal(t, fy.HasExtraWeek, true)

	here := must(cal.Locate("2024-02-03"))(t)
	q4 := here.Quarter.PeriodRef
	equal(t, q4, PeriodRef{LevelQuarter, 2023, 4})
	equal(t, must(cal.Format(q4))(t), "Q4 FY2023")
	equal(t, must(cal.FormatScheme(q4, "fy"))(t), "Q4 FY2023")
	equal(t, must(cal.Parse("Q4 FY2023"))(t), here.Quarter)

	equal(t, must(cal.Shift(q4, 1))(t).PeriodRef, PeriodRef{LevelQuarter, 2024, 1})
	equal(t, must(cal.Parent(q4))(t), fy)
	equal(t, len(must(cal.Children(q4, LevelPeriod))(t)), 3)
	equal(t, refs(must(cal.Years(2022, 2024))(t)), "year 2022/0 year 2023/0 year 2024/0")

	equal(t, refs(must(cal.Overlapping(LevelWeek, "2024-02-03", "2024-02-05"))(t)), "week 2023/53 week 2024/1")
	equal(t, refs(must(cal.Trailing(LevelQuarter, "2024-02-04", 2))(t)), "quarter 2023/4 quarter 2024/1")
	equal(t, must(cal.ToDate(LevelQuarter, "2024-02-03"))(t), ToDate{here.Quarter, "2023-10-29", "2024-02-04", 98})

	rows := must(cal.Dimension("2024-02-03", "2024-02-05"))(t)
	equal(t, []int{rows[0].FiscalYear, rows[1].FiscalYear}, []int{2023, 2024})
	equal(t, *rows[0].Labels["label_fy_quarter"], "Q4 FY2023")
	equal(t, len(rows[0].Labels), 2)
	equal(t, strings.Count(must(cal.DimensionCSV("2024-02-03", "2024-02-05"))(t), "\n"), 3)

	equal(t, must(cal.Explain("2024-02-03"))(t).CalendarID, cal.ID())
	equal(t, must(cal.Describe())(t).Text != "", true)
}

func TestCheck(t *testing.T) {
	cal := calendar(t)
	good := CheckRow{Label: "FY2023", Start: "2023-01-29", End: "2024-02-03"}
	unknown := CheckRow{Label: "nope", Start: "2023-01-29", End: "2024-02-03"}
	blank := CheckRow{Start: "2023-01-29", End: "2024-02-03"}
	q4 := PeriodRef{LevelQuarter, 2023, 4}
	out := must(cal.Check([]CheckRow{
		good,
		{PeriodRef: PeriodRef{Level: LevelYear, Year: 2023}, Start: "2023-01-29", End: "2024-02-03"},
		{PeriodRef: q4, Start: "2023-10-29", End: "2024-02-02"},
		unknown,
		blank,
	}, EndsInclusive))(t)
	statuses := make([]CheckStatus, len(out.Rows))
	for i, row := range out.Rows {
		statuses[i] = row.Status
	}
	equal(t, statuses, []CheckStatus{StatusMatch, StatusMatch, StatusMismatch, StatusUnknown, StatusUnknown})
	equal(t, out.Counts, CheckCounts{Match: 2, Mismatch: 1, Unknown: 2})
	equal(t, out.Rows[2].Period.PeriodRef, q4)
	equal(t, out.Rows[2].Period.LastDay, Date("2024-02-03"))
	equal(t, out.Rows[3].Period == nil, true)
	equal(t, out.Rows[3].Code, CodeLabelNotRecognised)
	equal(t, must(cal.Check([]CheckRow{good}, EndsExclusive))(t).Counts, CheckCounts{Mismatch: 1})
	equal(t, must(cal.Check(nil, EndsInclusive))(t).Counts, CheckCounts{})

	_, err := cal.Check([]CheckRow{good}, "")
	fails(t, err, CodeInvalidArgument, "ends")
	both := good
	both.PeriodRef = q4
	_, err = cal.Check([]CheckRow{good, both}, EndsInclusive)
	fails(t, err, CodeInvalidArgument, "rows[1].label")
	_, err = cal.Check([]CheckRow{{PeriodRef: PeriodRef{Year: 2023}, Start: good.Start, End: good.End}}, EndsInclusive)
	fails(t, err, CodeInvalidArgument, "rows[0].level")
	_, err = cal.Check([]CheckRow{{Label: "FY2023", Start: good.Start, End: "2024-02-30"}}, EndsInclusive)
	fails(t, err, CodeInvalidDate, "rows[0].end")
}

func refs(periods []Period) string {
	texts := make([]string, len(periods))
	for i, p := range periods {
		texts[i] = fmt.Sprintf("%s %d/%d", p.Level, p.Year, p.Index)
	}
	return strings.Join(texts, " ")
}

func TestValidateAndInfer(t *testing.T) {
	cal := calendar(t)
	equal(t, must(Validate(definition))(t), Identity{cal.ID(), cal.CanonicalJSON()})
	equal(t, must(NewCalendar(cal.CanonicalJSON()))(t).ID(), cal.ID())

	short := strings.Replace(definition, "[4, 5, 4, 4, 5, 4, 4, 5, 4, 4, 5, 4]", "[4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4]", 1)
	_, err := Validate(short)
	fails(t, err, CodeWeeksSumMismatch, "subdivision.periods")
	_, err = NewCalendar(short)
	fails(t, err, CodeWeeksSumMismatch, "subdivision.periods")

	result := must(Infer([]Date{"2023-01-28", "2024-02-03"}, nil))(t)
	equal(t, len(result.Candidates), 1)
	equal(t, result.Candidates[0].Undetermined, []string{"naming", "subdivision"})
	must(NewCalendar(string(result.Candidates[0].Definition)))(t)
	_, err = Infer(nil, nil)
	fails(t, err, CodeInvalidArgument, "year_ends")
	_, err = Infer([]Date{"2023-01-28"}, []Date{"2023-02-30"})
	fails(t, err, CodeInvalidDate, "quarter_ends[0]")
}

func TestErrorsComeFromTheCore(t *testing.T) {
	cal := calendar(t)
	_, err := cal.Locate("")
	fails(t, err, CodeInvalidDate, "date")
	_, err = cal.Period(PeriodRef{Level: "decade", Year: 2023})
	fails(t, err, CodeInvalidArgument, "level")
	_, err = cal.Period(PeriodRef{Level: LevelYear, Year: 2023, Index: 1})
	fails(t, err, CodeInvalidArgument, "index")
	_, err = cal.Period(PeriodRef{Level: LevelQuarter, Year: 2023})
	fails(t, err, CodePeriodNotFound, "index")
	_, err = cal.FormatScheme(PeriodRef{Level: LevelYear, Year: 2023}, "none")
	fails(t, err, CodeSchemeNotFound, "scheme")

	// Text that C cannot carry is an error, not cut short or changed.
	_, err = NewCalendar(definition + "\x00")
	fails(t, err, CodeInvalidJSON, "")
	_, err = NewCalendar(definition + "\xff")
	fails(t, err, CodeInvalidArgument, "")
	_, err = cal.Parse("FY2023\xff")
	fails(t, err, CodeInvalidArgument, "")

	twoSchemes := must(NewCalendar(strings.Replace(definition, `"schemes": {`,
		`"schemes": {"by_end": {"year_number": "end", "templates": {"year": "FY{yyyy}"}}, `, 1)))(t)
	_, err = twoSchemes.Parse("FY2024")
	first := fails(t, err, CodeAmbiguousLabel, "label")
	equal(t, len(first.Details.Candidates), 2)
	equal(t, strings.HasPrefix(err.Error(), "AMBIGUOUS_LABEL at label: "), true)
}

// AGENTS.md design rule 4: a type with a time of day must not become a date.
func TestTimestampsAreNotDates(t *testing.T) {
	date := reflect.TypeFor[Date]()
	for _, timestamp := range []reflect.Type{reflect.TypeFor[time.Time](), reflect.TypeFor[*time.Time]()} {
		// Go compiles Date(x) only for a convertible type.
		equal(t, timestamp.ConvertibleTo(date), false)
	}
	cal := calendar(t)
	_, err := cal.Locate("2024-02-03T00:00:00Z")
	fails(t, err, CodeInvalidDate, "date")
}

// AGENTS.md design rule 11: the lines marked to fail still fail.
func TestWrongTypesDoNotCompile(t *testing.T) {
	source := must(os.ReadFile(filepath.Join("typecheck", "wrong.go")))(t)
	var want []string
	for i, line := range strings.Split(string(source), "\n") {
		if strings.HasPrefix(line, "\t// wrong: ") {
			want = append(want, strconv.Itoa(i+2)) // the next line, counted from 1
		}
	}
	// -e reports every error, not only the first ten.
	output, _ := exec.Command("go", "build", "-gcflags=-e", "-tags=typecheck", "./typecheck").CombinedOutput()
	var got []string
	for _, match := range regexp.MustCompile(`wrong\.go:(\d+):`).FindAllStringSubmatch(string(output), -1) {
		got = append(got, match[1])
	}
	if got = slices.Compact(got); len(want) == 0 || !slices.Equal(got, want) {
		t.Errorf("errors on lines %v, want %v:\n%s", got, want, output)
	}
}

func TestGoroutinesShareACalendar(t *testing.T) {
	cal := calendar(t)
	var wait sync.WaitGroup
	for range 8 {
		wait.Go(func() {
			own, err := NewCalendar(definition)
			for range 100 {
				if err != nil {
					break
				}
				var got, want Location
				if got, err = cal.Locate("2024-02-03"); err == nil {
					want, err = own.Locate("2024-02-03")
				}
				if err == nil && !reflect.DeepEqual(got, want) {
					err = fmt.Errorf("got %v, want %v", got, want)
				}
			}
			if err != nil {
				t.Error(err)
			}
		})
	}
	wait.Wait()
}

func TestAPanicIsInternal(t *testing.T) {
	cal := calendar(t)
	good := cal.handle
	cal.handle = -16 // outside the memory
	_, err := cal.Describe()
	fails(t, err, CodeInternal, "")
	cal.handle = good
	_, err = cal.Describe()
	fails(t, err, CodeInternal, "")
}

// Every exported method, found by reflection so that a new one is covered too.
func TestACalendarNotFromNewCalendarIsAnError(t *testing.T) {
	for _, cal := range []*Calendar{nil, new(Calendar)} {
		value := reflect.ValueOf(cal)
		for i := range value.NumMethod() {
			method := value.Method(i)
			args := make([]reflect.Value, method.Type().NumIn())
			for n := range args {
				args[n] = reflect.Zero(method.Type().In(n))
			}
			out := method.Call(args)
			switch name := value.Type().Method(i).Name; name {
			case "ID", "CanonicalJSON":
				equal(t, out[0].String(), "")
			case "CallJSON":
				_, err := decode[Identity](out[0].String())
				fails(t, err, CodeInvalidArgument, "")
			default:
				err, _ := out[len(out)-1].Interface().(error)
				fails(t, err, CodeInvalidArgument, "")
			}
		}
	}
}

// The types that the operations return. The replay reads every result into its
// type and fails on a key that the type does not have. It does not see into
// DimensionRow, whose columns scripts/check_binding_types.py compares.
var results = map[string]func() any{
	"validate": func() any { return new(Identity) }, "locate": func() any { return new(Location) },
	"period": func() any { return new(Period) }, "shift": func() any { return new(Period) },
	"parent": func() any { return new(Period) }, "children": func() any { return new([]Period) },
	"years": func() any { return new([]Period) }, "format": func() any { return new(struct{ Label, Scheme string }) },
	"parse": func() any { return new(Period) }, "dimension": func() any { return new([]DimensionRow) },
	"dimension_csv": func() any { return new(string) }, "overlapping": func() any { return new([]Period) },
	"to_date": func() any { return new(ToDate) }, "trailing": func() any { return new([]Period) },
	"explain": func() any { return new(Explanation) }, "describe": func() any { return new(Description) },
	"infer": func() any { return new(InferResult) }, "check": func() any { return new(CheckResult) },
}

func TestConformanceReplay(t *testing.T) {
	if testing.Short() {
		t.Skip("the replay is long")
	}
	root := filepath.Join("..", "..")
	stream := must(os.Open(filepath.Join(root, "conformance", "cases.jsonl")))(t)
	defer stream.Close()
	folder := filepath.Join(root, "target", "transcripts")
	must(0, os.MkdirAll(folder, 0o777))(t)
	file := must(os.Create(filepath.Join(folder, "go.txt")))(t)
	transcript := bufio.NewWriter(file)

	lines := bufio.NewReader(stream)
	count := 0
	for {
		line, err := lines.ReadBytes('\n')
		if err == io.EOF && len(line) == 0 {
			break
		}
		if err != nil && err != io.EOF {
			t.Fatal(err)
		}
		var c struct{ ID, Definition, Op, Args string }
		must(0, json.Unmarshal(line, &c))(t)
		var result string
		switch c.Op {
		case "validate":
			result = ValidateJSON(c.Definition)
		case "infer":
			result = InferJSON(c.Args)
		default:
			result = CallJSON(c.Definition, c.Op, c.Args)
		}
		fmt.Fprintf(transcript, "%s\t%s\n", c.ID, result)
		count++
		if c.Op != "infer" { // infer takes no calendar
			if cal, err := NewCalendar(c.Definition); err != nil {
				// An invalid definition gives the same errors.
				_, want := decode[Identity](result)
				if !reflect.DeepEqual(err, want) {
					t.Errorf("%s: NewCalendar gives %v, want %v", c.ID, err, want)
				}
			} else if got := cal.CallJSON(c.Op, c.Args); got != result {
				t.Errorf("%s: with a calendar %s, without %s", c.ID, got, result)
			}
		}
		if err := readable(c.Op, result); err != nil {
			t.Errorf("%s: %v in %s", c.ID, err, result)
		}
	}
	must(0, transcript.Flush())(t)
	must(0, file.Close())(t)
	if count == 0 {
		t.Error("no cases")
	}
	t.Logf("%d cases", count)
}

// readable checks that the Go types hold everything in the core's JSON.
func readable(op, result string) error {
	into := any(&struct{ Errors Errors }{})
	if !strings.HasPrefix(result, `{"errors":`) {
		into = results[op]()
		if op == "validate" {
			result = strings.Replace(result, `"ok":true,`, "", 1) // no error says the same
		}
	}
	decoder := json.NewDecoder(bytes.NewReader([]byte(result)))
	decoder.DisallowUnknownFields()
	return decoder.Decode(into)
}

func BenchmarkNewCalendar(b *testing.B) {
	for b.Loop() {
		if _, err := NewCalendar(definition); err != nil {
			b.Fatal(err)
		}
	}
}

func BenchmarkLocate(b *testing.B) {
	cal, err := NewCalendar(definition)
	for b.Loop() {
		if err == nil {
			_, err = cal.Locate("2024-02-03")
		}
	}
	if err != nil {
		b.Fatal(err)
	}
}
