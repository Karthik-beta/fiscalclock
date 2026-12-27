// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! Replays `session.jsonl` and checks each reply.
//!
//! It also writes the replies to `target/transcripts/mcp-rust.txt`. The Python
//! and npm packages replay the same messages through their stdio servers, and
//! CI requires the files to be identical byte for byte. The expected results
//! come from the MCP specification, the examples in `spec/api-v1.md` and the
//! vectors `nrf-53-week-years` and `labels-ambiguous-india`.

use std::fs;
use std::path::Path;

use fiscalclock_mcp::{MAX_MESSAGE_BYTES, reply};
use serde_json::Value;

/// Whether `got` has every member of `want`. Arrays must have equal lengths.
fn subset(want: &Value, got: &Value) -> bool {
    match (want, got) {
        (Value::Object(w), Value::Object(g)) => w
            .iter()
            .all(|(k, v)| g.get(k).is_some_and(|other| subset(v, other))),
        (Value::Array(w), Value::Array(g)) => {
            w.len() == g.len() && w.iter().zip(g).all(|(a, b)| subset(a, b))
        }
        _ => want == got,
    }
}

#[test]
fn every_message_gets_the_expected_reply() {
    let root = Path::new(env!("CARGO_MANIFEST_DIR"));
    let session = fs::read_to_string(root.join("tests/session.jsonl")).unwrap();
    let mut transcript = String::new();
    for line in session.lines() {
        let entry: Value = serde_json::from_str(line).unwrap();
        let name = &entry["name"];
        let Some(out) = reply(entry["send"].as_str().unwrap()) else {
            assert!(entry["expect"].is_null(), "{name}: no reply");
            continue;
        };
        assert!(!out.contains('\n'), "{name}: a reply is one line");
        let got: Value = serde_json::from_str(&out).unwrap();
        assert!(subset(&entry["expect"], &got), "{name}: {out}");
        assert_eq!(got["jsonrpc"], "2.0", "{name}");
        assert_eq!(entry["expect"].get("id"), got.get("id"), "{name}: {out}");
        let result = &got["result"];
        if let Some(text) = result["content"][0]["text"].as_str() {
            let text: Value = serde_json::from_str(text).unwrap();
            match entry.get("tool_error") {
                Some(want) => {
                    assert!(subset(want, &text["errors"][0]), "{name}: {out}");
                    assert!(result.get("structuredContent").is_none(), "{name}");
                }
                None => assert_eq!(text, result["structuredContent"], "{name}"),
            }
        }
        transcript.push_str(&out);
        transcript.push('\n');
    }
    // The bindings' tests send the same two messages after the session.
    let long = reply(&"é".repeat(MAX_MESSAGE_BYTES)).unwrap();
    assert!(long.contains(r#""error":{"code":-32600,"#), "{long}");
    let last = reply(r#"{"jsonrpc":"2.0","id":"last","method":"ping"}"#).unwrap();
    transcript.push_str(&format!("{long}\n{last}\n"));

    let dir = root.join("../../target/transcripts");
    fs::create_dir_all(&dir).unwrap();
    fs::write(dir.join("mcp-rust.txt"), transcript).unwrap();
}

#[test]
fn the_example_in_the_description_is_valid() {
    let list = reply(r#"{"jsonrpc":"2.0","id":1,"method":"tools/list"}"#).unwrap();
    let list: Value = serde_json::from_str(&list).unwrap();
    let text = list["result"]["tools"][0]["description"].as_str().unwrap();
    let start = text.find('{').unwrap();
    let end = text.rfind('}').unwrap() + 1;
    let out = fiscalclock::json::validate(&text[start..end]);
    assert!(out.starts_with(r#"{"ok":true"#), "{out}");
}

#[test]
fn the_length_limit_is_exact() {
    let ping = r#"{"jsonrpc":"2.0","id":1,"method":"ping"}"#;
    let pad = " ".repeat(MAX_MESSAGE_BYTES - ping.len());
    assert!(reply(&format!("{ping}{pad}")).unwrap().contains("result"));
    assert!(reply(&format!("{ping}{pad} ")).unwrap().contains("error"));
}
