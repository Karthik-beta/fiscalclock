// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0

package fiscalclock

import (
	"bytes"
	"encoding/binary"
	"strings"

	"github.com/Karthik-beta/fiscalclock-go/internal/core"
)

const (
	pageSize = 1 << 16
	slotSize = 4 // one address
)

// instance is one copy of the core, with its own memory. It is not safe for
// concurrent use.
type instance struct {
	core *core.Module
	// The part of the core's memory that this package asked for, so the core's
	// allocator never uses it. Every call overwrites it.
	scratch, size int
	// A panic can leave the memory half-changed, so no call follows one.
	stopped bool
}

func newInstance() *instance {
	return &instance{core: core.New()}
}

// memory is valid until the core's memory grows.
func (in *instance) memory() []byte {
	return *in.core.Xmemory().Slice()
}

// text runs one call, and copies and frees the string whose address it returns.
// A 0 gives an empty text. In translated code a Rust panic is a Go panic, and so
// is a memory error, so both become INTERNAL here, as at the C ABI.
func (in *instance) text(call func() int32) (text string) {
	if in.stopped {
		return failed
	}
	defer func() {
		if recover() != nil {
			in.stopped = true
			text = failed
		}
	}()
	address := call()
	if address == 0 {
		return ""
	}
	rest := in.memory()[uint32(address):]
	text = string(rest[:bytes.IndexByte(rest, 0)])
	in.core.Xfiscalclock_string_free(address)
	return text
}

// write puts NUL-terminated texts in the core's memory, after a slot of
// slotSize bytes at in.scratch, and returns their addresses.
func (in *instance) write(texts ...string) []int32 {
	size := slotSize
	for _, text := range texts {
		size += len(text) + 1
	}
	if size > in.size {
		// shortcut: memory cannot be returned, so the old part is lost; reuse it
		// if one calendar must take many ever longer arguments.
		pages := (size + pageSize - 1) / pageSize
		before := in.core.Xmemory().Grow(int64(pages), 1<<16)
		if before < 0 {
			panic("the arguments do not fit in the core's memory")
		}
		in.scratch, in.size = int(before)*pageSize, pages*pageSize
	}
	addresses := make([]int32, len(texts))
	next := in.scratch + slotSize
	for i, text := range texts {
		addresses[i] = int32(next)
		// A NUL would end the C string early and hide the rest. U+0001 is invalid
		// in JSON wherever NUL is, so the core reports it.
		next += copy(in.memory()[next:], strings.ReplaceAll(text, "\x00", "\x01"))
		in.memory()[next] = 0
		next++
	}
	return addresses
}

// slot reads the address that the core wrote in the slot.
func (in *instance) slot() int32 {
	return int32(binary.LittleEndian.Uint32(in.memory()[in.scratch:]))
}
