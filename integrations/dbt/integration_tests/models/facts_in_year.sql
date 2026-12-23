-- SPDX-FileCopyrightText: The fiscalclock contributors
-- SPDX-License-Identifier: MIT OR Apache-2.0
select order_date from {{ ref('facts') }}
where {{ fiscalclock.period_filter('order_date', 'year', var('fiscal_year', 0)) }}
