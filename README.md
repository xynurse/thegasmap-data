# thegasmap-data

[![On GitHub's Eye View](https://img.shields.io/badge/on-GitHub's_Eye_View-39d0ff)](https://johnnythetank.github.io/githubs-eye-view/#layers=us-state-gas-prices)

Daily U.S. state gas price averages for [thegasmap.com](https://thegasmap.com), rebuilt automatically three times a day by GitHub Actions.

## Files

- `Prices/MasterGas.csv`: one row per state per day since November 2024. Columns: `State,Regular,Mid-Grade,Premium,Diesel,Date,Source`. Same layout as the AAAGas archive, plus `Source`.
- `status.json`: when the feed last ran, the newest day, and the health of every upstream source.

## Where the numbers come from

| Source value | Meaning |
| --- | --- |
| `AAA` | AAA Daily Fuel Gauge state averages, taken from open AAA archives ([AAAGas](https://github.com/jgreathouse9/AAAGas), [american-gas-tracker](https://github.com/Austinbrowns/american-gas-tracker)). |
| `GasBuddy calibrated to AAA` | AAA began blocking automated readers in late 2026. For later days, regular is GasBuddy's daily state average (from the open [gas_prices](https://github.com/nathanqthai/gas_prices) archive) shifted by each state's typical AAA minus GasBuddy gap. Mid-grade and premium add each state's recent AAA spread over regular. Diesel scales the last AAA diesel by EIA's weekly regional diesel average. |

Backtested over 240 days where both AAA and GasBuddy exist: calibrated regular is within about 1 cent of AAA (median) and 3 cents at the 90th percentile. Mid-grade and premium are about 1 cent. Diesel is about 6 to 9 cents.

Whenever a full AAA table shows up again in any source, those days switch back to `AAA` automatically.

## When something breaks

If no new day arrives for more than 2 days, the run fails (GitHub emails the repo owner) and an issue titled **Feed is stale** is opened with the source health log. It closes itself once data is fresh again.

The job uses only `git` and the runner's built-in `python3` with the standard library, with no marketplace actions and no pinned versions, so runner image updates cannot break it.
