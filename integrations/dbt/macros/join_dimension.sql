{#- SPDX-FileCopyrightText: The fiscalclock contributors -#}
{#- SPDX-License-Identifier: MIT OR Apache-2.0 -#}

{#- A left join from a fact's date column to the dimension. The column must be
    a DATE: casting a timestamp here would choose a time zone silently. -#}
{% macro join_dimension(date_column, alias='fc') -%}
left join {{ ref('fiscalclock', 'fiscalclock_dates') }} as {{ alias }}
    on {{ alias }}.date = {{ date_column }}
{%- endmacro %}
