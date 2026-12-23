# fiscalclock for C and C++

The C ABI of [fiscalclock](https://github.com/Karthik-beta/fiscalclock), the fiscal calendar engine: eight functions, declared in `include/fiscalclock.h`, that pass JSON text to the Rust core and return its JSON unchanged. The operations, their arguments and their results are those of the [API reference](https://github.com/Karthik-beta/fiscalclock/blob/main/spec/api-v1.md), and a calendar is a [JSON definition](https://github.com/Karthik-beta/fiscalclock/blob/main/spec/definition-v1.md). [ADR-0041](https://github.com/Karthik-beta/fiscalclock/wiki/ADR-0041-cross-language-contract) records the design.

## Example

```c
#include <stdio.h>

#include "fiscalclock.h"

/* An illustrative fiscal year from 1 April, named after the year it starts in. */
static const char *const DEFINITION =
    "{\"spec_version\": 1,"
    " \"year\": {\"type\": \"fixed_date\", \"start\": {\"month\": 4, \"day\": 1}},"
    " \"week\": {\"starts_on\": \"monday\", \"numbering\": \"contains_start\"},"
    " \"subdivision\": {\"type\": \"calendar_months\", \"month_start_day\": 1,"
    "                 \"quarters\": [3, 3, 3, 3]},"
    " \"naming\": {\"default\": \"fy\", \"schemes\": {\"fy\": {\"year_number\": \"start\","
    "            \"templates\": {\"year\": \"FY{yyyy}\"}}}}}";

int main(void) {
    char *errors;
    char *result;
    FiscalclockCalendar *calendar;

    if (fiscalclock_abi_version() >> 16 != 1) {
        fprintf(stderr, "this program needs ABI version 1\n");
        return 1;
    }

    calendar = fiscalclock_calendar_new(DEFINITION, &errors);
    if (!calendar) {
        fprintf(stderr, "%s\n", errors);
        fiscalclock_string_free(errors);
        return 1;
    }

    result = fiscalclock_calendar_call(calendar, "format",
                                       "{\"period\": {\"level\": \"year\", \"year\": 2024}}");
    printf("%s\n", result);
    fiscalclock_string_free(result);

    fiscalclock_calendar_free(calendar);
    return 0;
}
```

It prints:

```text
{"label":"FY2024","scheme":"fy"}
```

The test suite compiles this program as C and as C++ on every platform below, and checks what it prints.

## Rules

- **Strings** are NUL-terminated UTF-8. Free every string the library returns with `fiscalclock_string_free`, never with `free`, except the static one from `fiscalclock_version`. Free each once.
- **Errors** are the JSON `{"errors":[...]}` with the codes in the API reference. A NULL pointer or invalid UTF-8 is `INVALID_ARGUMENT` with an empty `path`. A panic inside the library is caught and returned as `INTERNAL`; Rust also prints its message to standard error.
- **Threads** may share one calendar, because a calendar never changes. Free it once, after the last call on it has returned.
- **Versions.** `fiscalclock_abi_version()` returns `major << 16 | minor`. Check that the major version is 1 when you load the library.

## Get the library

From 0.5.0, each [GitHub release](https://github.com/Karthik-beta/fiscalclock/releases) carries `fiscalclock-c-<version>-<target>.zip` for these platforms, with the header in `include/` and the libraries in `lib/`. [Verify a release download](https://github.com/Karthik-beta/fiscalclock/blob/main/SECURITY.md#verify-a-release-download) explains how to check where a file was built.

| Platform | Target | Shared library | Static library |
| --- | --- | --- | --- |
| Linux x86_64 | `x86_64-unknown-linux-gnu` | `libfiscalclock.so` | `libfiscalclock.a` |
| Linux arm64 | `aarch64-unknown-linux-gnu` | `libfiscalclock.so` | `libfiscalclock.a` |
| macOS arm64 | `aarch64-apple-darwin` | `libfiscalclock.dylib` | `libfiscalclock.a` |
| Windows x86_64 | `x86_64-pc-windows-msvc` | `fiscalclock.dll`, linked through `fiscalclock.dll.lib` | `fiscalclock.lib` |

The Linux libraries are built on Ubuntu 24.04. A distribution with an older glibc may not load them; build from source there. To build from source with Rust 1.85 or later, run this from a clone of the repository; the libraries go to `target/release/`:

```sh
cargo build --release --locked -p fiscalclock-ffi
```

## Link

These commands run in the unpacked folder, with the example saved as `example.c`.

| Platform | Shared library | Static library |
| --- | --- | --- |
| Linux | `cc example.c -Iinclude -Llib -lfiscalclock -Wl,-rpath,"$PWD/lib"` | `cc example.c -Iinclude lib/libfiscalclock.a -lgcc_s -lpthread -ldl -lm` |
| macOS | `cc example.c -Iinclude -Llib -lfiscalclock -Wl,-rpath,"$PWD/lib"` | `cc example.c -Iinclude lib/libfiscalclock.a` |
| Windows (Visual Studio) | `cl /MD example.c /Iinclude lib\fiscalclock.dll.lib` | `cl /MD example.c /Iinclude lib\fiscalclock.lib kernel32.lib ntdll.lib userenv.lib ws2_32.lib dbghelp.lib synchronization.lib` |

On Windows, put `fiscalclock.dll` next to the program or in a folder on `PATH`. The library uses the Visual C++ runtime DLL, so build with `/MD`. The system libraries in the static column are the ones that `rustc --print native-static-libs` lists.

## Licence

MIT OR Apache-2.0, at your option.
