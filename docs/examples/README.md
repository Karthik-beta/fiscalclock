# Example definitions used by the website

The website's guides show these definitions, and its code examples in [`website/examples/`](../../website/examples/) read them. They are illustrative and cite no filing. The year and week structure of `retail-4-5-4.json` matches the NRF 4-5-4 definition that a cited conformance vector checks, but its scheme name `nrf`, its label templates and its `extra_week.period` are illustrative choices, not NRF's.

| File | What it shows | Page |
| --- | --- | --- |
| [`retail-4-5-4.json`](retail-4-5-4.json) | A 4-5-4 retail calendar whose year ends on the Saturday nearest 31 January. Its definition is identical to that of the conformance vector [`nrf-53-week-years.json`](../../conformance/vectors/cited/nrf-53-week-years.json), which checks its 53-week years against the NRF's published list. That vector does not check the period that takes the extra week or the labels. | Quick start |
| [`missing-choices.json`](missing-choices.json) | A definition that leaves out `year_number` and `extra_week`, so validation rejects it. | Write a definition |
| [`april-march.json`](april-march.json) | A 1 April to 31 March year in calendar months, labelled `FY 2025-26`. Its definition is identical to that of the cited conformance vector [`reliance-annual-report-2024-25.json`](../../conformance/vectors/cited/reliance-annual-report-2024-25.json); its week start and templates are illustrative. | April to March financial year |
| [`4-4-5.json`](4-4-5.json) | An illustrative 4-4-5 calendar whose year ends on the last Saturday of December. It cites no filing. | 4-4-5 calendar |
| [`two-schemes.json`](two-schemes.json) | The same years with two naming schemes that both write `FY{yyyy}`, so a label such as `FY2024` is ambiguous. | Labels, and the `format` example in the API reference |
| [`last-saturday-september.json`](last-saturday-september.json) | A 4-4-5 year that ends on the last Saturday of September and gives the 53rd week to period 1. Its definition is identical to that of the cited conformance vector [`apple-10q-2023-12-30.json`](../../conformance/vectors/cited/apple-10q-2023-12-30.json). | Choosing where the 53rd week goes |
| [`short-year-labels.json`](short-year-labels.json) | A 1 April to 31 March year with two naming schemes that both write `FY{yy} Q{q}`, so `FY26 Q3` is ambiguous. Its year and quarter bounds are those of [`april-march.json`](april-march.json); the names are illustrative. | Labels |

[`reported-periods.csv`](reported-periods.csv) is an illustrative dataset for the `check` example in [`docs/cli.md`](../cli.md). It cites no filing.

`npm run test:examples` in `website/` runs every code example from this folder, so a change here that alters an example's output fails that check.
