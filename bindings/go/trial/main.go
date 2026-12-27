// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0

// Command trial measures one way to run the core from Go, for ADR-0059. It is
// removed again before review.
package main

import (
	"bufio"
	"encoding/json"
	"fmt"
	"os"
	"time"
)

const april = `{"spec_version":1,"year":{"type":"fixed_date","start":{"month":4,"day":1}},"week":{"starts_on":"monday","numbering":"contains_start"},"subdivision":{"type":"calendar_months","month_start_day":1,"quarters":[3,3,3,3]},"naming":{"default":"fy","schemes":{"fy":{"year_number":"start","templates":{"year":"FY{yyyy}"}}}}}`

func per(n int, f func()) time.Duration {
	begin := time.Now()
	for range n {
		f()
	}
	return time.Since(begin) / time.Duration(n)
}

func main() {
	fmt.Printf("start-up        %v\n", per(1, start))
	fmt.Printf("new calendar    %v\n", per(200, func() { newCalendar(april) }))
	call := newCalendar(april)
	fmt.Printf("locate          %v\n", per(20000, func() { call("locate", `{"date":"2024-02-03"}`) }))
	fmt.Printf("dimension 10 y  %v\n", per(10, func() { call("dimension", `{"start":"2020-01-01","end_exclusive":"2030-01-01"}`) }))
	in, _ := os.Open(os.Args[1])
	out, _ := os.Create(os.Args[2])
	w := bufio.NewWriter(out)
	begin := time.Now()
	for d := json.NewDecoder(in); ; {
		var c struct{ ID, Definition, Op, Args string }
		if d.Decode(&c) != nil {
			break
		}
		fmt.Fprintf(w, "%s\t%s\n", c.ID, run(c.Definition, c.Op, c.Args))
	}
	w.Flush()
	out.Close()
	fmt.Printf("replay          %v\n", time.Since(begin))
}
