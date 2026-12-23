-- SPDX-FileCopyrightText: The fiscalclock contributors
-- SPDX-License-Identifier: MIT OR Apache-2.0
-- The date dimension that fiscalclock exported into the project's seed, with
-- column types. No calendar arithmetic happens in SQL (ADR-0051).
{%- set seed = ref(var('fiscalclock_seed', 'fiscalclock_dimension')) -%}
{%- set columns = adapter.get_columns_in_relation(seed) if execute else [] -%}

{#- The fixed columns of spec/api-v1.md. Label columns are named by the definition. -#}
{%- set dates = [
    'date', 'year_start', 'year_last_day', 'quarter_start', 'quarter_last_day',
    'period_start', 'period_last_day', 'week_start', 'week_last_day'
] -%}
{%- set booleans = ['year_has_extra_week', 'period_has_extra_week', 'week_is_extra_week'] -%}
{%- set integers = [
    'fiscal_year', 'quarter', 'period', 'week',
    'day_of_year', 'day_of_quarter', 'day_of_period', 'day_of_week',
    'period_of_quarter', 'week_of_quarter', 'week_of_period',
    'year_seq', 'quarter_seq', 'period_seq', 'week_seq',
    'days_in_year', 'days_in_quarter', 'days_in_period', 'weeks_in_year'
] %}

select
{%- for column in columns %}
    {%- set name = column.name | lower %}
    {%- set quoted = adapter.quote(column.name) %}
    {%- if name in dates %}
    cast({{ quoted }} as date) as {{ quoted }}
    {%- elif name in booleans %}
    cast({{ quoted }} as {{ api.Column.translate_type('boolean') }}) as {{ quoted }}
    {%- elif name in integers %}
    cast({{ quoted }} as {{ dbt.type_int() }}) as {{ quoted }}
    {%- elif name == 'calendar_id' or name.startswith('label_') %}
    cast({{ quoted }} as {{ dbt.type_string() }}) as {{ quoted }}
    {%- else %}
    {{ quoted }}
    {%- endif %}
    {{- ',' if not loop.last }}
{%- else %}
    *
{%- endfor %}
from {{ seed }}
