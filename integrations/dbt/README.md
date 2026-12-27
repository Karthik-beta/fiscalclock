# fiscalclock for dbt

A dbt package that turns a date dimension exported by [fiscalclock](https://github.com/Karthik-beta/fiscalclock) into a model, with two macros to join facts to it and to filter by fiscal period. It contains no calendar arithmetic: fiscalclock computes every row, and the SQL reads them. [ADR-0051](https://github.com/Karthik-beta/fiscalclock/wiki/ADR-0051-dbt-package) records the design.

It is part of release 0.6. CI tests it with dbt 1.12 and the DuckDB adapter; other adapters and dbt 2 are not tested. It is not listed on the dbt Hub.

## Install

Add to `packages.yml` and run `dbt deps`:

```yaml
packages:
  - git: "https://github.com/Karthik-beta/fiscalclock.git"
    revision: v0.6.0 # before the 0.6.0 tag exists, a full commit hash
    subdirectory: "integrations/dbt"
```

## A 4-4-5 calendar with a 53rd week

A 4-4-5 calendar splits each quarter into periods of 4, 4 and 5 weeks. A year that ends on a fixed weekday, such as the last Saturday of December, sometimes has 53 weeks, and the definition has to say which period takes the extra one. This guide uses [`docs/examples/4-4-5.json`](../../docs/examples/4-4-5.json), an illustrative definition that cites no filing: the year ends on the last Saturday of December and period 12 takes the extra week. Replace it with your own.

1. Export the dimension into a seed. The range is half-open; this one is fiscal 2027 and 2028. With the [command-line interface](../../docs/cli.md):

   ```sh
   fiscalclock dimension --definition 4-4-5.json --start 2026-12-27 --end-exclusive 2028-12-31 --format csv > seeds/fiscalclock_dimension.csv
   ```

   With the Python package:

   ```python
   from pathlib import Path

   import fiscalclock

   calendar = fiscalclock.FiscalCalendar(Path("4-4-5.json").read_text(encoding="utf-8"))
   csv = calendar.dimension_csv("2026-12-27", "2028-12-31")
   Path("seeds/fiscalclock_dimension.csv").write_text(csv, encoding="utf-8", newline="")
   ```

2. Keep text columns as text. dbt guesses a seed's column types from its values, so declare `calendar_id`, and any label column whose template writes only digits, in your `dbt_project.yml`:

   ```yaml
   seeds:
     your_project:
       fiscalclock_dimension:
         +column_types:
           calendar_id: varchar
   ```

3. Run `dbt build`. The package's `fiscalclock_dates` model types the columns and tests that `date` is unique. Fiscal 2028 of this calendar is the 53-week year: it runs from 2027-12-26 to 2028-12-30, 371 days. `year_has_extra_week` is true on all of them, `period_has_extra_week` on those of period 12, and `week_is_extra_week` on the last seven.

4. Join facts and filter them. The fact column must be a `DATE`; convert a timestamp yourself, in the time zone your reporting uses.

   ```sql
   select fc.fiscal_year, fc.period, sum(o.amount) as amount
   from {{ ref('orders') }} as o
   {{ fiscalclock.join_dimension('o.order_date') }}
   where {{ fiscalclock.period_filter('o.order_date', 'quarter', 2028, 4) }}
   group by 1, 2
   ```

A fact dated outside the exported range gets `NULL` fiscal columns from the join and is left out by the filter, so export past your newest fact and add a `not_null` test on `fiscal_year` in your joined model.

## Reference

- `fiscalclock_dates`: a view over the seed. Set the variable `fiscalclock_seed` if your seed has another name. One seed holds one calendar.
- dbt 1.12 warns that `fiscalclock_dates` depends on a node of your project, which is how the package reads your seed. The flag `require_ref_searches_node_package_before_root: true`, under `flags:` in your `dbt_project.yml`, stops the warning.
- `fiscalclock.join_dimension(date_column, alias='fc')`: a `left join` to the model.
- `fiscalclock.period_filter(date_column, level, fiscal_year, number=none)`: `level` is `year`, `quarter`, `period` or `week`; every level but `year` takes a number.

## Tests

[`integration_tests/check.py`](integration_tests/check.py) builds the package on DuckDB and compares the model with `dimension` for the NRF, Apple and Vishay conformance vectors and for the calendar above:

```sh
python -m pip install --require-hashes -r .github/requirements/dbt.txt
python -I integrations/dbt/integration_tests/check.py
```
