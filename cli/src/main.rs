// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! The `fiscalclock` binary: reads the files named on the command line and
//! writes what [`fiscalclock_cli::run`] returns.

#![forbid(unsafe_code)]

use std::io::{Read, Write};
use std::process::ExitCode;

fn main() -> ExitCode {
    let mut read = |path: &str| {
        if path == "-" {
            let mut bytes = Vec::new();
            std::io::stdin().read_to_end(&mut bytes).map(|_| bytes)
        } else {
            std::fs::read(path)
        }
    };
    let out = fiscalclock_cli::run(std::env::args_os(), &mut read);
    let written = std::io::stdout()
        .lock()
        .write_all(&out.stdout)
        .and_then(|()| std::io::stdout().flush());
    let _ = std::io::stderr().write_all(out.stderr.as_bytes());
    match written {
        Ok(()) => ExitCode::from(out.code),
        Err(e) => {
            let _ = writeln!(std::io::stderr(), "error: cannot write the output: {e}");
            ExitCode::from(2)
        }
    }
}
