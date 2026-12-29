# fiscalclock date table for Power BI (trial)

A trial of 0.7: does an exported date table, with its sort order and hierarchy, load in Power BI Desktop? **Yes**: every step of the [manual test](#manual-test) gave the expected result on 29 December 2026, in Power BI Desktop 2.161.851.0 with an export of `fiscalclock` 0.6.0. This is an example, not a supported product. CI checks the script against the export and parses it with Microsoft's TMDL library, which does not run the Power Query step.

[`make_tmdl.py`](make_tmdl.py) writes one [TMDL view](https://learn.microsoft.com/en-us/power-bi/transform-model/desktop-tmdl-view) script from a CSV that fiscalclock exported. The script defines the table `FiscalDate`:

- a Power Query step that reads the CSV, with a type for every column;
- every `label_` column sorted by the matching `_seq` column;
- one hierarchy for each naming scheme: year, quarter, period, week, date;
- the table marked as a date table on `date`.

## Use

1. Export the date dimension of your definition, with the [command-line interface](../../docs/cli.md) or `dimension_csv`.
2. `python -I integrations/powerbi/make_tmdl.py fiscal_date.csv fiscal_date.tmdl`
3. `python -I integrations/powerbi/check.py fiscal_date.tmdl fiscal_date.csv`
4. In Power BI Desktop, open TMDL view, paste the script, select **Apply**, then **Refresh**.

The script holds the full path of the CSV. Make it again after moving the file, or when a new export has different columns. A label template that does not name one period, such as `Q{q}` without a year, cannot be sorted, and `check.py` reports it. A naming scheme with the name of a column, such as `date` or `week`, is refused, because its hierarchy would share the name.

## Manual test

About 10 minutes, with Power BI Desktop on Windows. No account or sign-in is needed. Export [`docs/examples/retail-4-5-4.json`](../../docs/examples/retail-4-5-4.json), an illustrative definition, from `2022-01-01` to `2028-01-01` as `retail-4-5-4.csv`, and make `retail-4-5-4.tmdl` from it. `python -I integrations/powerbi/test.py <folder>` writes both, with the released `fiscalclock` installed. Note your Power BI Desktop version.

1. Open a blank report, open **TMDL view** (left edge), paste the whole of `retail-4-5-4.tmdl` and select **Apply**. Expected: a success message, and a table `FiscalDate` in the Data pane.
2. Select **Refresh**. Expected: 2,191 rows load without an error.
3. In **Table view**, select the column `date`. Expected: its type is Date, and the table is shown as marked as a date table.
4. Select `label_nrf_quarter`, then look at **Column tools** > **Sort by column**. Expected: `quarter_seq`. `label_nrf_week` shows `week_seq`.
5. In **Report view**, add a **Matrix** visual. Put the hierarchy `nrf` on **Rows** and `date` on **Values** as a count. Expected: rows `FY2021` to `FY2027` in that order, with 371 for `FY2023` and 364 for `FY2024`.
6. Expand `FY2023`, then `FY2023 Q4`, then its last period. Expected: quarters in order `Q1` to `Q4`; the last week is `FY2023 W53` with 7.

The trial passes if every step gives the expected result. Otherwise, copy the first error message.
