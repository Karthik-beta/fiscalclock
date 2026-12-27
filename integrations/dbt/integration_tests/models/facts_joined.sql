-- SPDX-FileCopyrightText: The fiscalclock contributors
-- SPDX-License-Identifier: MIT OR Apache-2.0
select f.order_date, fc.fiscal_year, fc.quarter
from {{ ref('facts') }} as f
{{ fiscalclock.join_dimension('f.order_date') }}
