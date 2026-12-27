// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0

package fiscalclock

import (
	"bytes"
	"context"
	_ "embed"
	"encoding/binary"
	"strings"

	"github.com/tetratelabs/wazero"
	"github.com/tetratelabs/wazero/api"
)

// The C ABI in crates/ffi, compiled for wasm32-unknown-unknown. go:embed needs
// a package variable; it is a string, so nothing can change its bytes.
//
//go:embed fiscalclock.wasm
var wasm string

const pageSize = 1 << 16

// instance is one running copy of the module, with its own memory. It is not
// safe for concurrent use.
type instance struct {
	module api.Module
	// The part of the module's memory that this package asked for, so the core's
	// allocator never uses it. Every call overwrites it.
	scratch, size uint32
	// A trap can leave the memory half-changed, so no call follows one.
	trapped bool
}

func (e *Engine) instantiate() (*instance, error) {
	// An empty name lets many instances run at once.
	module, err := e.runtime.InstantiateModule(context.Background(), e.module, wazero.NewModuleConfig().WithName(""))
	return &instance{module: module}, err
}

func (in *instance) close() {
	_ = in.module.Close(context.Background())
}

// invoke calls an export, and reports false if it trapped now or earlier.
func (in *instance) invoke(export string, args ...uint64) (uint64, bool) {
	if in.trapped {
		return 0, false
	}
	results, err := in.module.ExportedFunction(export).Call(context.Background(), args...)
	if err != nil {
		in.trapped = true
		return 0, false
	}
	if len(results) == 0 {
		return 0, true
	}
	return results[0], true
}

// write puts NUL-terminated texts after a 4-byte slot at in.scratch, and
// returns their addresses.
func (in *instance) write(texts ...string) ([]uint64, bool) {
	size := 4
	for _, text := range texts {
		size += len(text) + 1
	}
	memory := in.module.Memory()
	if size > int(in.size) {
		// shortcut: memory cannot be returned, so the old part is lost; reuse it
		// if one calendar must take many ever longer arguments.
		pages := (size + pageSize - 1) / pageSize
		if pages >= 1<<15 {
			return nil, false
		}
		before, ok := memory.Grow(uint32(pages))
		if !ok {
			return nil, false
		}
		in.scratch, in.size = before*pageSize, uint32(pages)*pageSize
	}
	addresses := make([]uint64, len(texts))
	at := in.scratch + 4
	for i, text := range texts {
		addresses[i] = uint64(at)
		// A NUL would end the C string early and hide the rest. U+0001 is invalid
		// in JSON wherever NUL is, so the core reports it.
		text = strings.ReplaceAll(text, "\x00", "\x01") + "\x00"
		if !memory.WriteString(at, text) {
			return nil, false
		}
		at += uint32(len(text))
	}
	return addresses, true
}

// take copies a string that the core returned, and frees it.
func (in *instance) take(address uint64) string {
	memory := in.module.Memory()
	rest, ok := memory.Read(uint32(address), memory.Size()-uint32(address))
	end := bytes.IndexByte(rest, 0)
	if !ok || end < 0 {
		return failed
	}
	text := string(rest[:end])
	in.invoke("fiscalclock_string_free", address)
	return text
}

// call runs an export that takes a calendar, unless it is 0, and texts, and
// returns the core's text.
func (in *instance) call(export string, calendar uint64, texts ...string) string {
	args, ok := in.write(texts...)
	if !ok {
		return failed
	}
	if calendar != 0 {
		args = append([]uint64{calendar}, args...)
	}
	address, ok := in.invoke(export, args...)
	if !ok {
		return failed
	}
	return in.take(address)
}

// newCalendar returns a calendar, or 0 and the core's errors.
func (in *instance) newCalendar(definition string) (uint64, string) {
	args, ok := in.write(definition)
	if !ok {
		return 0, failed
	}
	calendar, ok := in.invoke("fiscalclock_calendar_new", args[0], uint64(in.scratch))
	if !ok {
		return 0, failed
	}
	if calendar != 0 {
		return calendar, ""
	}
	slot, ok := in.module.Memory().Read(in.scratch, 4)
	if !ok {
		return 0, failed
	}
	return 0, in.take(uint64(binary.LittleEndian.Uint32(slot)))
}
