// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! The committed schema, and its copies in the npm and PyPI packages, equal
//! the generated one. When they differ, this test rewrites them and fails, so
//! `cargo test -p fiscalclock-schema` twice regenerates the files.

use std::fs;
use std::path::Path;

const COPIES: [&str; 3] = [
    "spec/definition-v1.schema.json",
    "bindings/js/definition-v1.schema.json",
    "bindings/python/python/fiscalclock/definition-v1.schema.json",
];

#[test]
fn committed_schema_is_generated() {
    let root = Path::new(env!("CARGO_MANIFEST_DIR")).join("../..");
    let schema = fiscalclock_schema::schema();
    let mut stale = Vec::new();
    for copy in COPIES {
        let path = root.join(copy);
        // Compare with LF line endings, which a Windows checkout may change.
        let current = fs::read_to_string(&path)
            .unwrap_or_default()
            .replace("\r\n", "\n");
        if current != schema {
            fs::write(&path, &schema).expect("write the schema");
            stale.push(copy);
        }
    }
    assert!(
        stale.is_empty(),
        "regenerated {stale:?}; review and commit them"
    );
}
