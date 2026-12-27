// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0

//go:build trial_cgo

package main

/*
#cgo CFLAGS: -I${SRCDIR}/../../../crates/ffi/include
#cgo linux LDFLAGS: ${SRCDIR}/../../../target/release/libfiscalclock.a -lgcc_s -lpthread -ldl -lm
#cgo windows LDFLAGS: ${SRCDIR}/../../../target/release/fiscalclock.lib -lkernel32 -lntdll -luserenv -lws2_32 -ldbghelp -lsynchronization
#include <stdlib.h>
#include "fiscalclock.h"
*/
import "C"
import "unsafe"

func start() { C.fiscalclock_abi_version() }

func c(s string) *C.char { return C.CString(s) }

func free(s *C.char) { C.free(unsafe.Pointer(s)) }

func take(s *C.char) string {
	defer C.fiscalclock_string_free(s)
	return C.GoString(s)
}

func newCalendar(definition string) func(op, args string) string {
	d := c(definition)
	defer free(d)
	calendar := C.fiscalclock_calendar_new(d, nil) // never freed: this is a trial
	return func(op, args string) string {
		o, a := c(op), c(args)
		defer free(o)
		defer free(a)
		return take(C.fiscalclock_calendar_call(calendar, o, a))
	}
}

func run(definition, op, args string) string {
	d, o, a := c(definition), c(op), c(args)
	defer free(d)
	defer free(o)
	defer free(a)
	switch op {
	case "validate":
		return take(C.fiscalclock_validate(d))
	case "infer":
		return take(C.fiscalclock_infer(a))
	}
	return take(C.fiscalclock_call(d, o, a))
}
