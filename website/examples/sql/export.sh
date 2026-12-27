# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
fiscalclock dimension --definition retail-4-5-4.json --start 2023-01-29 --end-exclusive 2024-02-04 --format parquet > fiscal_date.parquet
fiscalclock dimension --definition retail-4-5-4.json --start 2023-01-29 --end-exclusive 2024-02-04 --format csv > fiscal_date.csv
fiscalclock dimension --definition retail-4-5-4.json --start 2023-01-29 --end-exclusive 2024-02-04 --format sql --table fiscal_date --create-table > fiscal_date.sql
