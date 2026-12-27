// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0

//go:build trial_wasm2go

package main

import (
	"bytes"

	"github.com/Karthik-beta/fiscalclock-go/trial/core"
)

type module struct {
	*core.Module
	scratch int32
}

func newModule() module {
	m := core.New()
	return module{m, int32(m.Xmemory().Grow(4, 65536)) << 16}
}

func (m module) write(texts ...string) (at []int32) {
	next := m.scratch
	for _, text := range texts {
		at = append(at, next)
		next += int32(copy((*m.Xmemory().Slice())[next:], text+"\x00"))
	}
	return at
}

func (m module) take(address int32) string {
	rest := (*m.Xmemory().Slice())[uint32(address):]
	text := string(rest[:bytes.IndexByte(rest, 0)])
	m.Xfiscalclock_string_free(address)
	return text
}

func start() { newModule().Xfiscalclock_abi_version() }

func newCalendar(definition string) func(op, args string) string {
	m := newModule()
	calendar := m.Xfiscalclock_calendar_new(m.write(definition)[0], 0)
	return func(op, args string) string {
		at := m.write(op, args)
		return m.take(m.Xfiscalclock_calendar_call(calendar, at[0], at[1]))
	}
}

func run(definition, op, args string) string {
	m := newModule()
	at := m.write(definition, op, args)
	switch op {
	case "validate":
		return m.take(m.Xfiscalclock_validate(at[0]))
	case "infer":
		return m.take(m.Xfiscalclock_infer(at[2]))
	}
	return m.take(m.Xfiscalclock_call(at[0], at[1], at[2]))
}
