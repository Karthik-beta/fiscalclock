# Benchmarks

`fiscalclock-bench` times the JSON API calls that every binding makes. The `bench` job of [`ci.yml`](../.github/workflows/ci.yml) builds it for a commit and for its base (`HEAD^1`), runs the two in turns three times on one runner, and fails when the fastest time of any case is more than 25% above the base's ([`scripts/check_bench.py`](../scripts/check_bench.py)). This is the Roadmap's Gate G benchmark item ([ADR-0040](https://github.com/Karthik-beta/fiscalclock/wiki/ADR-0040-adversarial-testing-in-the-quality-track)).

To compare two builds by hand, save three runs of each to a file and pass both to the script:

```sh
python -I scripts/check_bench.py base.txt head.txt
```

## Measured spread

As of 27 Dec 2026.

| Case | Runs | Across runners: slowest / fastest | Same benchmarked code on `main`: largest difference | Same runner, one run each: largest difference | Same runner, fastest of three: largest difference |
| --- | ---: | ---: | ---: | ---: | ---: |
| april-march `dimension` | 118 | 2.22x | 112% | 17% | 3% |
| april-march `locate` | 118 | 2.00x | 92% | 20% | 0% |
| april-march `overlapping` | 118 | 1.90x | 82% | 17% | 2% |
| april-march `period` | 118 | 1.97x | 97% | 3% | 1% |
| april-march `to_date` | 118 | 1.92x | 89% | 14% | 2% |
| april-march `trailing` | 118 | 2.03x | 94% | 16% | 3% |
| retail-4-5-4 `dimension` | 118 | 2.23x | 103% | 17% | 4% |
| retail-4-5-4 `locate` | 118 | 2.08x | 85% | 20% | 8% |
| retail-4-5-4 `overlapping` | 118 | 1.92x | 86% | 19% | 1% |
| retail-4-5-4 `period` | 118 | 1.86x | 66% | 13% | 2% |
| retail-4-5-4 `to_date` | 118 | 2.06x | 86% | 20% | 9% |
| retail-4-5-4 `trailing` | 118 | 2.06x | 100% | 6% | 3% |

- **Across runners** is every `ci` run from 12 to 27 Dec 2026 whose `bench` job printed all twelve cases. The raw times, with run IDs, are in [`across-runners.tsv`](across-runners.tsv); a run is at `https://github.com/Karthik-beta/fiscalclock/actions/runs/<run>`. These mix code changes with runner differences, so the third column keeps only pushes to `main` that have the same `crates/core`, `bench`, `Cargo.lock` and example definitions (20 pairs). A fixed time limit would have to allow more than 112%, which is why the job compares on one runner instead.
- **Same runner** is [run 52086417240](https://github.com/Karthik-beta/fiscalclock/actions/runs/52086417240): four jobs, on three processor models, each running one build ten times. The raw times are in [`same-runner.tsv`](same-runner.tsv). "Fastest of three" takes every other run as base and the rest as head, over every window of six consecutive runs.

## The threshold

25% is about three times the largest difference between the fastest of three runs of one unchanged build. No case in the 20 windows of the same-runner data exceeds it, while with one run per side the largest difference is 20%.

The false-alarm rate this implies is below what the data can resolve: 0 of 20 windows, but the windows overlap and come from four jobs. The data also time one binary against itself, so they leave out how two builds of different code can differ for reasons such as code layout.

A pull request that makes a case slower on purpose raises `THRESHOLD`, or removes the case, in the same pull request and says why.
