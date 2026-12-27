// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0

package main

import fiscalclock "trial/wz"

var engine *fiscalclock.Engine

func start() { engine, _ = fiscalclock.NewEngine() }

func newCalendar(definition string) func(op, args string) string {
	c, err := engine.NewCalendar(definition)
	if err != nil {
		panic(err)
	}
	return c.CallJSON
}

func run(definition, op, args string) string {
	switch op {
	case "validate":
		return engine.ValidateJSON(definition)
	case "infer":
		return engine.InferJSON(args)
	}
	return engine.CallJSON(definition, op, args)
}
