// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! Runs every `$ fiscalclock …` command in the `console` blocks of
//! `docs/cli.md` from the repository root, and checks that it prints the
//! lines below it (standard output, then standard error).

use std::path::Path;

/// Splits a command line on spaces outside single quotes, as a POSIX shell does
/// for these examples.
fn words(line: &str) -> Vec<String> {
    let mut out = Vec::new();
    let mut word = String::new();
    let mut quoted = false;
    for c in line.chars() {
        match c {
            '\'' => quoted = !quoted,
            ' ' if !quoted => {
                if !word.is_empty() {
                    out.push(std::mem::take(&mut word));
                }
            }
            _ => word.push(c),
        }
    }
    assert!(!quoted, "unclosed quote in {line}");
    out.push(word);
    out
}

#[test]
fn docs_examples_print_what_the_page_shows() {
    let root = Path::new(env!("CARGO_MANIFEST_DIR")).join("..");
    let page = std::fs::read_to_string(root.join("docs/cli.md"))
        .unwrap()
        .replace("\r\n", "\n");
    let mut commands = 0;
    for block in page.split("```console\n").skip(1) {
        let block = &block[..block.find("```").unwrap()];
        for example in block.split("$ ").skip(1) {
            let (line, want) = example.split_once('\n').unwrap();
            let args = words(line);
            assert_eq!(args[0], "fiscalclock");
            let out = fiscalclock_cli::run(&args, &mut |path: &str| std::fs::read(root.join(path)));
            let got = format!("{}{}", String::from_utf8(out.stdout).unwrap(), out.stderr);
            assert_eq!(got.trim_end(), want.trim_end(), "docs/cli.md: $ {line}");
            commands += 1;
        }
    }
    assert!(commands >= 7, "only {commands} commands in docs/cli.md");
}

#[test]
fn words_split_like_a_shell() {
    assert_eq!(words("a 'b c' d"), ["a", "b c", "d"]);
    assert_eq!(words(r#"--args '{"x":1}'"#), ["--args", r#"{"x":1}"#]);
}
