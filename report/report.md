# Did 24/7 speed cameras make New York's streets safer?

**An independent check of a city claim, and a forecast for the next cameras**

Justin Ashton, December 2026

## Summary

On August 1, 2022, New York's school-zone speed cameras went from weekday hours to 24/7. The city later reported
9% fewer injuries at camera locations than at locations without cameras. I rebuilt the comparison from
raw crash and ticket records.

- **The 9% holds up, with a wide range.** Injury crashes near cameras fell 9% in the new hours compared with other
  parts of the same streets (95% interval 3% to 15%).
- **A stricter test is less certain.** It gives 7%, with a range from a 15% drop to no change. Over a longer
  window the drop is 4% to 5% and not statistically significant.
- **Crashes can be forecast by corner.** A model using past crashes and road features gives a list of 100
  candidate sites that beats random choice by more than five to one.

## Why this is a useful natural experiment

Before the switch, cameras ran on weekdays from 6 a.m. to 10 p.m. Nights and weekends were uncovered. Then every
camera changed on the same day. Ticket records confirm it: 136 night and weekend tickets in July 2022, and
384,143 in August.

![Night and weekend camera tickets by month.](../figures/01_switch.png)

The city doesn't publish camera locations, so I rebuilt them from the street names on 30 million tickets. 98% of
fixed-camera locations were placed on the map. The analysis uses 1,443 camera sites that worked steadily
through both years.

## How the comparison works

Crashes are sorted three ways:

| Comparison | Groups | What it rules out |
|:---|:---|:---|
| Place | Within a quarter mile of a camera, or farther along the same street | Citywide changes |
| Hours | Newly covered hours, or hours already covered | Changes on camera streets at all hours |
| Time | The year before, or the year after | Permanent differences between places |

The city's approach uses place and time. My main estimate uses all three. I fixed that choice before estimating it, and
uncertainty comes from resampling whole streets, because crashes on one street are related.

**What could it detect?** Tested on crashes from before the switch, the main estimate could reliably find a drop
of about 11%. A true effect of 7% to 9% would often give a borderline result.

## What happened to injury crashes

| Injury crashes | Year before | Year after | Change |
|:---|---:|---:|---:|
| Camera stretches, new hours | 3,554 | 3,366 | -5.3% |
| Comparison stretches, new hours | 4,057 | 4,224 | +4.1% |
| Camera stretches, old hours | 5,528 | 5,762 | +4.2% |
| Comparison stretches, old hours | 6,623 | 7,032 | +6.2% |

Three of the four groups got worse. Only camera stretches in the new hours improved.

![Estimated change in injury crashes.](../figures/02_main_effect.png)

Taken at face value, the estimates mean about 270 to 330 fewer injury crashes a year on these stretches. The main
estimate's range runs from no change to about 575 fewer.

## How fragile is the answer?

![The same estimates under other reasonable choices.](../figures/03_sensitivity.png)

- **Other outcomes and hours agree on direction.** The drop is largest for people injured and for nights.
- **The time window matters most.** With two years on each side, the drop is 5% by the city's method and 4% by
  the main method, and neither is statistically significant.
- **The year before the switch ran high.** A fake switch date in August 2021 shows a 7% rise on camera streets.
  It isn't statistically significant, but part of the later drop could be a return to normal.
- **A fake switch in August 2023 shows nothing,** as it should.

![Main estimate by quarter, compared with the year before the switch.](../figures/04_by_quarter.png)

## Forecasting where crashes will happen

Crash counts at a corner behave like claims on an insurance policy: rare, random and unevenly spread. 65% of
corners had no injury crash in the test year. I compared two models with simple averages of past crashes,
chose the model on 2024-25, and scored it once on August 2025 to July 2026.

| Method | Variation explained | Injury crashes at its 100 sites |
|:---|---:|---:|
| Credibility average (insurance standard) | 45% | 410 |
| Poisson regression | 51% | 452 |
| Boosted trees (chosen) | 52% | 437 |
| Random eligible corners | | 78 |

![Forecast quality on the test year.](../figures/05_forecast.png)

The models forecast better than the averages, but for picking 100 sites the gap is small. Crash history does most of the work.
Every site is within a quarter mile of a school, as state law requires, and more than a quarter mile
from any camera.

![Candidate sites for August 2026 onward.](../figures/06_candidate_sites.png)

## Recommendations

1. **Keep the 24/7 hours.** The evidence leans toward fewer injury crashes, and no check suggested harm.
2. **Publish a range with the headline.** "9%, likely between 3% and 15%" is more honest, and the stricter test is
   weaker still.
3. **Use crash history to shortlist sites, then measure speeds.** Cameras address speeding, and the forecast counts
   every kind of injury crash.

## Limits

- The switch was not randomized, and there are no hourly traffic counts to rule out changes in night driving.
- If drivers also slowed down on comparison stretches, the true effect is larger than estimated.
- Crash records come from police reports, which miss some crashes.
- The estimate covers longer hours at existing cameras, not the effect of installing new ones.

Code, data sources and tests: <https://github.com/asht007n/nyc-speed-camera-switch>
