# Did 24/7 speed cameras make New York's streets safer?

An independent check of a city claim, and a forecast of where the next cameras could go. Python, SQL
(DuckDB) and six years of NYC Open Data.

**Short answer:** probably, but the evidence is less certain than the city's headline. New York reported 9% fewer
injuries at camera locations after cameras began running nights and weekends. Rebuilding the comparison
from raw data gives the same 9% for injury crashes, with a range of 3% to 15%. A stricter test gives
7%, and its range just reaches zero.

The short version is in [report/report.pdf](report/report.pdf).

## The question

New York's school-zone speed cameras used to run on weekdays from 6 a.m. to 10 p.m. On August 1, 2022,
every camera switched to 24/7. The same cameras stayed on the same streets and only the hours changed, which
makes it a natural experiment.

[The city's report](https://a860-gpp.nyc.gov/downloads/m039k943r?locale=en) says injuries fell 9%
compared with locations without cameras. It gives no margin of error. I wanted to know:

1. Does the result hold up when rebuilt from the raw crash records, and how certain is it?
2. Can next year's crashes be forecast well enough to choose new camera sites?

![Night and weekend camera tickets by month](figures/01_switch.png)

## Key findings

**1. The city's number checks out, with a wide range around it.**

| Change in injury crashes, one year before vs one year after | Estimate | 95% interval |
|---|---|---|
| Camera vs comparison stretches, new hours (close to the city's method) | -9.0% | -15.0% to -2.8% |
| The same stretches, hours when cameras were already on | -1.8% | -6.2% to +2.8% |
| All comparisons combined (main estimate) | -7.3% | -14.6% to +0.3% |

The second row is a check. Nothing changed in those hours, and the estimate is close to zero, as it should be.

![Main estimates](figures/02_main_effect.png)

**2. The size depends on the years compared.** With two years on each side, the drop shrinks to 4% to 5%
and is no longer statistically significant. The year before the switch ran somewhat high on camera streets,
which may flatter the one-year comparison. Every other check also shows a drop, most with less certainty.

![Sensitivity checks](figures/03_sensitivity.png)

**3. Crashes can be forecast by corner.** On a year the model never saw, it explained 52% of the variation
between 43,145 corners. A credibility average, the standard insurance method for short records, explained 45%.

**4. Targeting by forecast finds far more crashes than chance, but a simple average does nearly as well.**
Choosing 100 legal sites without a camera using data up to July 2025 would have covered 437 injury crashes
the next year. A random 100 would have covered about 78, and a three-year average of past crashes 410.

![Candidate sites](figures/06_candidate_sites.png)

## What I would tell the city

- **Keep the 24/7 hours.** The estimates lean toward fewer injury crashes, and no check showed harm.
- **Report a range, not just 9%.** The data supports anything from almost no change to a 15% drop.
- **Use crash history to choose sites.** The 100 candidates are in
  [results/site_list.csv](results/site_list.csv). They still need a speed study, since cameras address
  speeding and not every crash.

## Method

| Step | Approach |
|---|---|
| Camera locations | Rebuilt from 30 million tickets and matched to the city street map; 98% of fixed locations placed |
| Groups | Crashes within a quarter mile of a steadily working camera, against the rest of the same streets |
| Main estimate | Triple difference: camera vs comparison stretches, new vs old hours, before vs after |
| Uncertainty | Bootstrap over 618 whole streets, since crashes on one street are related |
| Power | Measured on crashes from before the switch, then the main comparison was fixed before estimating it |
| Checks | Other outcomes, hours, distances and time windows, plus two fake switch dates |
| Forecast | Poisson regression and boosted trees against three simple averages; chosen on 2024-25, tested once on 2025-26 |
| Site list | Within a quarter mile of a school, no camera within a quarter mile, spaced apart |

The main test could reliably detect a drop of about 11%. An effect of 7% or 9% is smaller than that, so a
borderline result is what this much data would be expected to give.

## Limitations

- This is a natural experiment, not a randomized trial. Camera streets may have changed for other reasons.
- Drivers may have slowed down on nearby streets too. That would make the true effect larger than the estimate.
- Crash records come from police reports, and minor crashes often go unreported. Injury crashes are the main
  outcome for that reason.
- There is no traffic count by hour and street, so a change in night traffic could look like a change in safety.
- The estimate is about longer hours at existing cameras. It doesn't say what a new camera would prevent.
- The forecast uses today's speed limits and lane counts for past years.

## How to run it

Needs Python 3.10 or newer.

```
git clone https://github.com/asht007n/nyc-speed-camera-switch.git
cd nyc-speed-camera-switch
pip install -r requirements-dev.txt
python run_all.py
pytest
```

The first run downloads about 35 MB. The city's ticket data is slow to query, so this can take 30 minutes or more.
After that, the analysis takes about two minutes. The tests use made-up data and don't need the download.

## Layout

```
cameras/     download, street matching, study design, estimates and forecasts
scripts/     the analysis, in four numbered steps
sql/         DuckDB queries for cleaning, camera activity and the switch check
tests/       checks by hand, by simulation and against statsmodels
results/     the numbers behind the findings, as CSV and JSON
figures/     charts
report/      the short report
```
