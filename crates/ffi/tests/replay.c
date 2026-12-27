/* SPDX-FileCopyrightText: The fiscalclock contributors
 * SPDX-License-Identifier: MIT OR Apache-2.0
 *
 * Runs every conformance case through the C ABI, once with a calendar handle
 * and once without, and writes the same transcript as the other languages'
 * suites. c_suite.py compiles and runs it: replay <cases> <transcript>.
 *
 * <cases> holds each case's id, definition, op and args, each ended by a NUL,
 * so C needs no JSON parser. */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "fiscalclock.h"

static void fail(const char *what, const char *id) {
    fprintf(stderr, "%s: %s\n", id, what);
    exit(1);
}

/* The whole file and its size. */
static char *read_file(const char *path, size_t *size) {
    FILE *file = fopen(path, "rb");
    long end = 0;
    char *text;
    if (!file || fseek(file, 0, SEEK_END) || (end = ftell(file)) <= 0) {
        fail("cannot read this file, or it is empty", path);
    }
    rewind(file);
    *size = (size_t)end;
    text = malloc(*size);
    if (!text || fread(text, 1, *size, file) != *size || text[*size - 1] != '\0') {
        fail("cannot read this file to its last NUL", path);
    }
    fclose(file);
    return text;
}

/* Runs one case without a handle. An operation with its own C function gets a
 * line here. */
static char *run(const char *definition, const char *op, const char *args) {
    if (strcmp(op, "validate") == 0) {
        return fiscalclock_validate(definition);
    }
    if (strcmp(op, "infer") == 0) {
        return fiscalclock_infer(args);
    }
    return fiscalclock_call(definition, op, args);
}

/* Runs one case again with a calendar handle and requires the same result. */
static void check_handle(const char *id, const char *definition, const char *op,
                         const char *args, const char *want) {
    char *errors, *got;
    FiscalclockCalendar *calendar = fiscalclock_calendar_new(definition, &errors);
    if (!calendar == !errors) {
        fail("expected a calendar or errors, and not both", id);
    }
    got = calendar ? fiscalclock_calendar_call(calendar, op, args) : errors;
    if (strcmp(want, got) != 0) {
        fail("the results with and without a handle differ", id);
    }
    fiscalclock_calendar_free(calendar);
    fiscalclock_string_free(got);
}

int main(int argc, char **argv) {
    size_t size;
    char *cases, *at, *end;
    FILE *transcript;
    int count = 0;

    if (argc != 3) {
        fail("usage: replay <cases> <transcript>", argv[0]);
    }
    if (fiscalclock_abi_version() >> 16 != 1) {
        fail("the library's ABI major version is not 1", argv[0]);
    }
    cases = read_file(argv[1], &size);
    end = cases + size;
    transcript = fopen(argv[2], "wb");
    if (!transcript) {
        fail("cannot write this file", argv[2]);
    }

    for (at = cases; at < end; count++) {
        const char *field[4];
        char *out;
        int i;
        for (i = 0; i < 4; i++) {
            if (at >= end) {
                fail("the last case is cut short", argv[1]);
            }
            field[i] = at;
            at += strlen(at) + 1;
        }
        /* id, definition, op, args */
        out = run(field[1], field[2], field[3]);
        if (strcmp(field[2], "infer") != 0) { /* infer takes no calendar */
            check_handle(field[0], field[1], field[2], field[3], out);
        }
        fprintf(transcript, "%s\t%s\n", field[0], out);
        fiscalclock_string_free(out);
    }

    if (ferror(transcript) || fclose(transcript)) {
        fail("cannot write this file", argv[2]);
    }
    free(cases);
    printf("%d cases\n", count);
    return 0;
}
