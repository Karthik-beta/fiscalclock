-- SPDX-FileCopyrightText: The fiscalclock contributors
-- SPDX-License-Identifier: MIT OR Apache-2.0
\i fiscal_date.sql

SELECT fiscal_year, quarter, min("date") AS first_day, max("date") AS last_day, count(*) AS days
FROM fiscal_date
GROUP BY fiscal_year, quarter
ORDER BY fiscal_year, quarter;
