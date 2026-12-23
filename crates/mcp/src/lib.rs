// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! The fiscalclock MCP server as a pure function (ADR-0048).
//!
//! [`reply`] maps one JSON-RPC message to at most one reply. It does no I/O and
//! keeps no state; the Python and npm packages each wrap it in a loop over
//! standard input and output, so both give the same bytes.
//!
//! It speaks revision 2026-07-28 of the Model Context Protocol, which has no
//! handshake, and the two revisions before it, which open with `initialize`.
//! A request that carries the 2026-07-28 `_meta` fields is answered under that
//! revision, and any other under the earlier ones.

#![forbid(unsafe_code)]

mod tools;

use serde::Deserialize;
use serde::de::IgnoredAny;
use serde_json::value::RawValue;

/// The longest message [`reply`] reads, in bytes of UTF-8. A caller that reads
/// a stream can stop storing a line one byte after this.
pub const MAX_MESSAGE_BYTES: usize = 1 << 20;

const MODERN: &str = "2026-07-28";
/// Revisions with the `initialize` handshake, latest first. The ones before
/// 2025-06-18 have no structured content.
const LEGACY: [&str; 2] = ["2025-11-25", "2025-06-18"];

const PARSE_ERROR: i32 = -32700;
const INVALID_REQUEST: i32 = -32600;
const METHOD_NOT_FOUND: i32 = -32601;
const INVALID_PARAMS: i32 = -32602;
const UNSUPPORTED_PROTOCOL_VERSION: i32 = -32022;

const SERVER_INFO: &str = concat!(
    r#"{"name":"fiscalclock","version":""#,
    env!("CARGO_PKG_VERSION"),
    r#""}"#
);
const CAPABILITIES: &str = r#"{"tools":{}}"#;
const INSTRUCTIONS: &str = "Computes fiscal years, quarters, periods and weeks from a calendar definition that you pass to every call. There are no built-in calendars: write the definition from what the user or their documents say, ask about any choice it needs that you do not know, and check it with validate_calendar first. When the user knows only dates that fiscal years ended on, infer_calendar finds the definitions that fit them. Show the user what describe_calendar says before relying on a definition. Every interval includes start and excludes end_exclusive. A failed call returns errors, each with a stable code, the path of the bad field and often a hint. An ambiguous label returns every candidate; ask the user which one they mean.";
/// The tool list changes only with the package version, so an hour is safe.
const CACHE_HINTS: &str = r#","ttlMs":3600000,"cacheScope":"public""#;

/// Answers one JSON-RPC message, or returns `None` for a notification.
///
/// ```
/// let out = fiscalclock_mcp::reply(r#"{"jsonrpc":"2.0","id":1,"method":"ping"}"#);
/// assert_eq!(out.as_deref(), Some(r#"{"jsonrpc":"2.0","id":1,"result":{}}"#));
/// ```
pub fn reply(message: &str) -> Option<String> {
    let reject = |code, text: &str| Some(envelope(None, Err(RpcError::new(code, text))));
    if message.len() > MAX_MESSAGE_BYTES {
        return reject(
            INVALID_REQUEST,
            "the message is longer than 1,048,576 bytes",
        );
    }
    if serde_json::from_str::<IgnoredAny>(message).is_err() {
        return reject(PARSE_ERROR, "the message is not valid JSON");
    }
    let Some(m) = object::<Message>(message) else {
        return reject(
            INVALID_REQUEST,
            "the message is not one JSON object with unique keys (batches are not supported)",
        );
    };
    if m.id.is_some_and(|id| !valid_id(id)) {
        return reject(INVALID_REQUEST, "id must be a string or an integer");
    }
    let version = m.jsonrpc.and_then(string);
    let Some(method) = m
        .method
        .and_then(string)
        .filter(|_| version.as_deref() == Some("2.0"))
    else {
        let e = RpcError::new(
            INVALID_REQUEST,
            "a message needs \"jsonrpc\": \"2.0\" and a method name",
        );
        return Some(envelope(m.id, Err(e)));
    };
    // Without an id it is a notification, which must not be answered.
    let id = m.id?;
    Some(envelope(Some(id), respond(&method, m.params)))
}

/// Every field stays raw, so that a wrong type still leaves the `id` to echo.
#[derive(Deserialize)]
struct Message<'a> {
    #[serde(borrow)]
    jsonrpc: Option<&'a RawValue>,
    // `Option` alone would read `"id": null` as no id, which is a notification.
    #[serde(borrow, default, deserialize_with = "present")]
    id: Option<&'a RawValue>,
    #[serde(borrow)]
    method: Option<&'a RawValue>,
    #[serde(borrow)]
    params: Option<&'a RawValue>,
}

fn present<'de, D: serde::Deserializer<'de>>(d: D) -> Result<Option<&'de RawValue>, D::Error> {
    <&RawValue>::deserialize(d).map(Some)
}

#[derive(Default, Deserialize)]
struct Params<'a> {
    #[serde(borrow, rename = "_meta")]
    meta: Option<&'a RawValue>,
    #[serde(borrow, rename = "protocolVersion")]
    protocol_version: Option<&'a RawValue>,
    #[serde(borrow)]
    cursor: Option<&'a RawValue>,
    #[serde(borrow)]
    name: Option<&'a RawValue>,
    #[serde(borrow)]
    arguments: Option<&'a RawValue>,
}

#[derive(Default, Deserialize)]
struct Meta<'a> {
    #[serde(borrow, rename = "io.modelcontextprotocol/protocolVersion")]
    version: Option<&'a RawValue>,
    #[serde(borrow, rename = "io.modelcontextprotocol/clientCapabilities")]
    capabilities: Option<&'a RawValue>,
    #[serde(borrow, rename = "io.modelcontextprotocol/clientInfo")]
    client: Option<&'a RawValue>,
}

struct RpcError {
    code: i32,
    message: String,
    data: Option<String>,
}

impl RpcError {
    fn new(code: i32, message: impl Into<String>) -> RpcError {
        RpcError {
            code,
            message: message.into(),
            data: None,
        }
    }
}

fn respond(method: &str, params: Option<&RawValue>) -> Result<String, RpcError> {
    let invalid = |text: &str| RpcError::new(INVALID_PARAMS, text);
    let params: Params = match params {
        None => Params::default(),
        Some(p) => object(p.get())
            .ok_or_else(|| invalid("params must be a JSON object with unique keys"))?,
    };
    let meta: Meta = match params.meta {
        None => Meta::default(),
        Some(m) => object(m.get())
            .ok_or_else(|| invalid("_meta must be a JSON object with unique keys"))?,
    };
    // server/discover exists only in the modern revision.
    let modern = method == "server/discover"
        || [meta.version, meta.capabilities, meta.client]
            .iter()
            .any(Option::is_some);
    if modern {
        let version = meta.version.and_then(string).ok_or_else(|| {
            invalid("_meta needs the string io.modelcontextprotocol/protocolVersion")
        })?;
        if version != MODERN {
            return Err(RpcError {
                code: UNSUPPORTED_PROTOCOL_VERSION,
                message: "Unsupported protocol version".into(),
                data: Some(format!(
                    r#"{{"supported":["{MODERN}"],"requested":{}}}"#,
                    quote(&version)
                )),
            });
        }
        if !meta.capabilities.is_some_and(|c| c.get().starts_with('{')) {
            return Err(invalid(
                "_meta needs the object io.modelcontextprotocol/clientCapabilities",
            ));
        }
    }
    let cache = if modern { CACHE_HINTS } else { "" };
    let fields = match (method, modern) {
        ("server/discover", _) => format!(
            r#""supportedVersions":["{MODERN}"],"capabilities":{CAPABILITIES},"instructions":{}{cache}"#,
            quote(INSTRUCTIONS)
        ),
        ("initialize", false) => {
            let asked = params
                .protocol_version
                .and_then(string)
                .ok_or_else(|| invalid("protocolVersion must be a string"))?;
            let version = LEGACY.iter().find(|v| **v == asked).unwrap_or(&LEGACY[0]);
            format!(
                r#""protocolVersion":"{version}","capabilities":{CAPABILITIES},"serverInfo":{SERVER_INFO},"instructions":{}"#,
                quote(INSTRUCTIONS)
            )
        }
        ("ping", false) => String::new(),
        ("tools/list", _) => {
            if params.cursor.is_some() {
                return Err(invalid("unknown cursor: the tool list has one page"));
            }
            format!(r#""tools":{}{cache}"#, tools::list())
        }
        ("tools/call", _) => {
            let name = params
                .name
                .and_then(string)
                .ok_or_else(|| invalid("name must be a string"))?;
            let arguments = params.arguments.map_or("{}", RawValue::get);
            if !arguments.starts_with('{') {
                return Err(invalid("arguments must be a JSON object"));
            }
            match tools::call(&name, arguments) {
                None => return Err(invalid(&format!("Unknown tool: {name}"))),
                Some(Ok(out)) => format!(
                    r#""content":[{{"type":"text","text":{}}}],"structuredContent":{out},"isError":false"#,
                    quote(&out)
                ),
                // No structured content: errors do not match the output schema.
                Some(Err(errors)) => format!(
                    r#""content":[{{"type":"text","text":{}}}],"isError":true"#,
                    quote(&errors)
                ),
            }
        }
        _ => {
            return Err(RpcError::new(
                METHOD_NOT_FOUND,
                format!("Method not found: {method}"),
            ));
        }
    };
    Ok(if modern {
        format!(
            r#"{{"resultType":"complete",{fields},"_meta":{{"io.modelcontextprotocol/serverInfo":{SERVER_INFO}}}}}"#
        )
    } else {
        format!("{{{fields}}}")
    })
}

fn envelope(id: Option<&RawValue>, outcome: Result<String, RpcError>) -> String {
    // The protocol's schema has no null id: an unreadable one is left out.
    let id = id.map_or(String::new(), |id| format!(r#""id":{},"#, id.get()));
    match outcome {
        Ok(result) => format!(r#"{{"jsonrpc":"2.0",{id}"result":{result}}}"#),
        Err(e) => {
            let data = e.data.map_or(String::new(), |d| format!(r#","data":{d}"#));
            format!(
                r#"{{"jsonrpc":"2.0",{id}"error":{{"code":{},"message":{}{data}}}}}"#,
                e.code,
                quote(&e.message)
            )
        }
    }
}

fn valid_id(raw: &RawValue) -> bool {
    string(raw).is_some()
        || serde_json::from_str::<i64>(raw.get()).is_ok()
        || serde_json::from_str::<u64>(raw.get()).is_ok()
}

fn string(raw: &RawValue) -> Option<String> {
    serde_json::from_str(raw.get()).ok()
}

/// Reads a JSON object. The check is needed because serde also fills a struct
/// from an array.
fn object<'a, T: Deserialize<'a>>(text: &'a str) -> Option<T> {
    if !text.trim_start().starts_with('{') {
        return None;
    }
    serde_json::from_str(text).ok()
}

fn quote(text: &str) -> String {
    serde_json::Value::from(text).to_string()
}
