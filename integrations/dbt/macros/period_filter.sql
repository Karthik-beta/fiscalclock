{#- SPDX-FileCopyrightText: The fiscalclock contributors -#}
{#- SPDX-License-Identifier: MIT OR Apache-2.0 -#}

{#- A condition that is true when date_column falls in one fiscal period, for
    example period_filter('order_date', 'quarter', 2028, 4). A year takes no
    number; quarter, period and week take the value of that column. -#}
{% macro period_filter(date_column, level, fiscal_year, number=none) -%}
{%- if level not in ['year', 'quarter', 'period', 'week'] -%}
    {{ exceptions.raise_compiler_error("period_filter: level must be year, quarter, period or week, not " ~ level) }}
{%- endif -%}
{%- if (level == 'year') != (number is none) -%}
    {{ exceptions.raise_compiler_error("period_filter: a quarter, period or week takes a number, and a year takes none") }}
{%- endif -%}
{{ date_column }} in (
    select fd.date from {{ ref('fiscalclock', 'fiscalclock_dates') }} as fd
    where fd.fiscal_year = {{ fiscal_year }}
    {%- if level != 'year' %} and fd.{{ level }} = {{ number }}{% endif %}
)
{%- endmacro %}
