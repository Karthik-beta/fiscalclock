-- SPDX-FileCopyrightText: The fiscalclock contributors
-- SPDX-License-Identifier: MIT OR Apache-2.0
CREATE TABLE fiscal_date AS SELECT * FROM read_parquet('fiscal_date.parquet');

SELECT fiscal_year, quarter, min("date") AS first_day, max("date") AS last_day, count(*) AS days
FROM fiscal_date
GROUP BY fiscal_year, quarter
ORDER BY fiscal_year, quarter;
