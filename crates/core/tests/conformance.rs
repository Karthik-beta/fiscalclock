// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! Replays `conformance/cases.jsonl` through the JSON API that the bindings
//! wrap and writes each raw output to `target/transcripts/rust.txt`.
//! The Python and JavaScript runners
//! write the same transcript, and CI requires the three files to be identical.

use std::collections::BTreeMap;
use std::fs;
use std::path::{Path, PathBuf};

use fiscalclock::json;
use serde_json::Value;

/// Vectors this crate believes are wrong against the current spec. Each entry
/// must still fail, so the list cannot go stale once a vector is regenerated.
const DISPUTED: &[(&str, &str)] = &[];

fn vector_files(dir: &Path, out: &mut Vec<PathBuf>) {
    for entry in fs::read_dir(dir).unwrap() {
        let path = entry.unwrap().path();
        if path.is_dir() {
            vector_files(&path, out);
        } else if path.extension().is_some_and(|e| e == "json") {
            out.push(path);
        }
    }
}

fn subset(want: &Value, got: &Value) -> bool {
    match (want, got) {
        (Value::Object(w), Value::Object(g)) => w
            .iter()
            .all(|(k, v)| g.get(k).is_some_and(|gv| subset(v, gv))),
        _ => want == got,
    }
}

fn error_matches(want: &Value, got: &Value) -> bool {
    want["code"] == got["code"]
        && want["path"] == got["path"]
        && want.get("details").is_none_or(|d| *d == got["details"])
}

fn run_case(definition: &str, op: &str, args: &str) -> String {
    if op == "validate" {
        json::validate(definition)
    } else if op == "infer" {
        json::infer(args)
    } else {
        json::call(definition, op, args)
    }
}

fn check_case(out: String, case: &Value) -> Result<(), String> {
    let op = case["op"].as_str().unwrap();
    let got: Value = serde_json::from_str(&out).map_err(|e| format!("output is not JSON: {e}"))?;
    let ok = if let Some(want) = case.get("expect") {
        *want == got
    } else if let Some(want) = case.get("expect_subset") {
        subset(want, &got)
    } else {
        let errors = got["errors"].as_array().cloned().unwrap_or_default();
        match &case["expect_error"] {
            Value::Array(want) => {
                want.len() == errors.len()
                    && want.iter().zip(&errors).all(|(w, g)| error_matches(w, g))
            }
            want => errors.first().is_some_and(|g| error_matches(want, g)),
        }
    };
    if ok {
        Ok(())
    } else {
        let mut shown = out;
        shown.truncate(600);
        Err(format!("{op} {} -> {shown}", case["args"]))
    }
}

#[test]
fn every_conformance_vector_passes() {
    let root = Path::new(env!("CARGO_MANIFEST_DIR")).join("../..");
    let stream = fs::read_to_string(root.join("conformance/cases.jsonl")).unwrap();
    assert!(!stream.is_empty(), "no cases in conformance/cases.jsonl");
    let mut failures = Vec::new();
    let mut disputed = BTreeMap::new();
    let mut transcript = String::new();
    for line in stream.lines() {
        let case: Value = serde_json::from_str(line).unwrap();
        let id = case["id"].as_str().unwrap();
        let (file, _) = id.rsplit_once('#').unwrap();
        let out = run_case(
            case["definition"].as_str().unwrap(),
            case["op"].as_str().unwrap(),
            case["args"].as_str().unwrap(),
        );
        transcript.push_str(&format!("{id}\t{out}\n"));
        let result = check_case(out, &case);
        if let Some(&(name, _)) = DISPUTED.iter().find(|(name, _)| *name == file) {
            *disputed.entry(name).or_insert(false) |= result.is_err();
        } else if let Err(error) = result {
            failures.push(format!("{id}: {error}"));
        }
    }
    for (file, still_fails) in disputed {
        if still_fails {
            eprintln!("disputed and still failing: {file}");
        } else {
            failures.push(format!(
                "{file}: listed as disputed but now passes; remove it from DISPUTED"
            ));
        }
    }
    let dir = root.join("target/transcripts");
    fs::create_dir_all(&dir).unwrap();
    fs::write(dir.join("rust.txt"), transcript).unwrap();
    eprintln!("conformance: {} cases", stream.lines().count());
    assert!(failures.is_empty(), "{}", failures.join("\n"));
}

// The baseline skips candidates, so changes documented by earlier candidates
// of the same release still apply until the final release combines their notes.
fn current_release_sections(changelog: &str) -> String {
    let mut sections = changelog.split("\n## [").skip(1);
    let mut notes = sections.next().expect("Unreleased section").to_owned();
    let latest = sections.next().expect("release section");
    notes.push_str(latest);
    let version = latest.split_once(']').expect("release heading").0;
    if let Some((base, _)) = version.split_once("-rc.") {
        let prefix = format!("{base}-rc.");
        for candidate in sections.take_while(|s| s.starts_with(&prefix)) {
            notes.push_str(candidate);
        }
    }
    notes
}

#[test]
fn previous_vectors_use_only_the_current_release_series() {
    let notes = "## [Unreleased]\n## [0.4.0-rc.3]\n## [0.4.0-rc.2]\n## [0.3.0]\n## [0.3.0-rc.1]";
    let changelog = format!("Changelog\n{notes}");
    assert_eq!(
        current_release_sections(&changelog),
        "Unreleased]0.4.0-rc.3]0.4.0-rc.2]"
    );
    assert_eq!(
        current_release_sections(&changelog.replace("0.4.0-rc.3", "0.4.0")),
        "Unreleased]0.4.0]"
    );
}

/// The previous release's vectors against this core (ADR-0040, Gate E item 6).
/// `scripts/previous_vectors.py` writes the release tag's vectors to
/// `target/previous-vectors/`. Every case passes, except a case that the
/// current release sections of `CHANGELOG.md`, or a fragment in `changelog.d/` waiting
/// for the next release, names in backticks as `file.json#index`,
/// beside the issue that changed it. A listed case that passes is reported,
/// not failed, because the changelog records a release and is not edited after it.
#[test]
#[ignore = "needs target/previous-vectors; run scripts/previous_vectors.py"]
fn previous_release_vectors() {
    let base = Path::new(env!("CARGO_MANIFEST_DIR")).join("../..");
    let root = base.join("target/previous-vectors");
    let changelog = fs::read_to_string(base.join("CHANGELOG.md")).unwrap();
    let mut newest = current_release_sections(&changelog);
    for entry in fs::read_dir(base.join("changelog.d")).unwrap() {
        let path = entry.unwrap().path();
        if path.file_name().unwrap() != "README.md" {
            newest.push_str(&fs::read_to_string(path).unwrap());
        }
    }
    let listed: Vec<&str> = newest
        .split('`')
        .skip(1)
        .step_by(2)
        .filter(|s| s.contains(".json#"))
        .collect();
    let mut files = Vec::new();
    vector_files(&root, &mut files);
    files.sort();
    assert!(!files.is_empty(), "no vectors under {}", root.display());
    let (mut cases, mut differ, mut unlisted) = (0, Vec::new(), Vec::new());
    for file in &files {
        let rel = file
            .strip_prefix(&root)
            .unwrap()
            .to_string_lossy()
            .replace('\\', "/");
        let vector: Value = serde_json::from_str(&fs::read_to_string(file).unwrap()).unwrap();
        let definition = vector["definition"].to_string();
        for (i, case) in vector["cases"].as_array().unwrap().iter().enumerate() {
            cases += 1;
            let id = format!("{rel}#{i}");
            let op = case["op"].as_str().unwrap();
            let out = run_case(&definition, op, &case["args"].to_string());
            if let Err(e) = check_case(out, case) {
                differ.push(id.clone());
                if !listed.contains(&id.as_str()) {
                    unlisted.push(format!("{id}: {e}"));
                }
            }
        }
    }
    let passing: Vec<_> = listed
        .iter()
        .filter(|id| !differ.iter().any(|d| d == *id))
        .collect();
    eprintln!(
        "previous release: {cases} cases, {} differ; listed in CHANGELOG.md but passing: {passing:?}",
        differ.len()
    );
    assert!(
        unlisted.is_empty(),
        "{} case(s) differ and are not listed in the current release sections or fragments:\n{}",
        unlisted.len(),
        unlisted.join("\n")
    );
}
