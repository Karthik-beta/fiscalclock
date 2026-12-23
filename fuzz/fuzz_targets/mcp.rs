// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! The MCP server on arbitrary text, as a whole message and as the definition
//! in a call of each tool: no panic, and every reply is one line of JSON-RPC.
#![no_main]

use libfuzzer_sys::fuzz_target;
use serde_json::Value;

const CALLS: &[(&str, &str)] = &[
    ("validate_calendar", ""),
    ("describe_calendar", r#","from":2023,"to":2024"#),
    ("locate_dates", r#","dates":["2024-02-03","2024-02-29"]"#),
    ("get_period", r#","level":"year","year":2024"#),
    ("get_period", r#","label":"FY2024""#),
    (
        "list_periods",
        r#","level":"period","start":"2023-01-01","end_exclusive":"2025-01-01""#,
    ),
];

fn check(reply: &str) {
    assert!(!reply.contains('\n'), "more than one line: {reply}");
    let v: Value =
        serde_json::from_str(reply).unwrap_or_else(|e| panic!("not JSON ({e}): {reply}"));
    assert_eq!(v["jsonrpc"], "2.0", "{reply}");
    assert!(
        v.get("result").is_some() != v.get("error").is_some(),
        "{reply}"
    );
    let result = &v["result"];
    if let Some(text) = result["content"][0]["text"].as_str() {
        fiscalclock_fuzz::check(text);
        let text: Value = serde_json::from_str(text).unwrap();
        assert_eq!(result["isError"], text.get("errors").is_some(), "{reply}");
        if let Some(structured) = result.get("structuredContent") {
            assert_eq!(*structured, text, "{reply}");
        }
    }
}

fuzz_target!(|data: &[u8]| {
    let Ok(text) = std::str::from_utf8(data) else {
        return;
    };
    if let Some(reply) = fiscalclock_mcp::reply(text) {
        check(&reply);
    }
    for (tool, rest) in CALLS {
        let message = format!(
            r#"{{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{{"name":"{tool}","arguments":{{"definition":{text}{rest}}}}}}}"#
        );
        check(&fiscalclock_mcp::reply(&message).expect("a request gets a reply"));
    }
});
