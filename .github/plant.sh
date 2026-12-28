# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
# name, expected status, file, sed expression
sed -i "$4" "$3"
if git diff --quiet; then echo "the plant changed nothing"; exit 1; fi
if python3 -I scripts/behaviour.py compare HEAD | cut -c1-500; [ "${PIPESTATUS[0]}" = 0 ]; then echo "NOT CAUGHT"; exit 1; fi
git checkout -q -- crates
grep "\"status\": \"$2\"" target/behaviour/behaviour.json || exit 1
echo "caught: $1"
