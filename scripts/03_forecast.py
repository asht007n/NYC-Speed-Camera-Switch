"""Forecast injury crashes by corner and test a list of new camera sites."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cameras import forecast, pipeline
from cameras.design import QUARTER_MILE
from cameras.streets import to_degrees, to_meters

N_SITES = 100
# Study years run August to July. Year 4 is 2023-24, year 5 is 2024-25, year 6 is 2025-26.
TRAIN, VALIDATE, TEST, NEXT = 4, 5, 6, 7


def forecasts(inputs, counts, train_years, target):
    """Forecasts for the target year from every method."""
    x = pd.concat([inputs[year] for year in train_years])
    y = np.concatenate([counts["injury"][year] for year in train_years])
    past = counts["injury"][[target - 3, target - 2, target - 1]]
    table = pd.DataFrame({
        "Last year's count": past[target - 1],
        "Three-year average": past.mean(axis=1),
        "Credibility average": forecast.credibility(past)[0],
    })
    table["Poisson regression"] = forecast.PoissonModel().fit(x, y).predict(inputs[target])
    table["Boosted trees"] = forecast.boosted_trees().fit(x, y).predict(inputs[target])
    return table


def corners_on(corners, corridors):
    """Corners that touch any of the given streets."""
    keys = corners["borough"] + "|" + corners["street"].str.replace(" ", "")
    return set(corners.loc[keys.isin(corridors), "corner_id"])


def eligible_corners(table, inputs, schools, uncertain):
    """Near a school, as state law requires, and not already near a camera.

    `uncertain` holds corners on streets with a camera that couldn't be placed, since
    that camera might be right there.
    """
    school_xy = to_meters(schools["latitude"], schools["longitude"])
    distance, _ = cKDTree(school_xy).query(table[["x", "y"]])
    return ((distance <= QUARTER_MILE) & (inputs["cameras_nearby"] == 0)
            & ~table.index.isin(uncertain))


def main():
    _, crashes, places, activity, _, corners = pipeline.build()
    schools = pd.read_csv(pipeline.DATA / "nyc_schools.csv.gz")
    table = forecast.corner_table(corners)
    counts = forecast.yearly_counts(crashes, table.index)
    inputs = {year: forecast.make_inputs(table, counts, activity, year)
              for year in (TRAIN, VALIDATE, TEST, NEXT)}

    # Pick the model on year 5, then score it once on year 6
    validation = forecasts(inputs, counts, [TRAIN], VALIDATE)
    test = forecasts(inputs, counts, [TRAIN, VALIDATE], TEST)
    rows = []
    for stage, target, predictions in [("validation", VALIDATE, validation), ("test", TEST, test)]:
        for method in predictions:
            rows.append({"stage": stage, "method": method,
                         **forecast.score(counts["injury"][target], predictions[method])})
    scores = pd.DataFrame(rows)
    models = scores[(scores["stage"] == "validation")
                    & scores["method"].isin(["Poisson regression", "Boosted trees"])]
    chosen = models.loc[models["deviance_explained"].idxmax(), "method"]

    # Calibration on the test year, in ten groups with equal forecast crashes
    actual = counts["injury"][TEST]
    ranked = test[chosen].sort_values()
    tenth = np.minimum((ranked.cumsum() / ranked.sum() * 10).astype(int), 9) + 1
    calibration = pd.DataFrame({"group": tenth, "forecast": ranked, "actual": actual}).groupby(
        "group").agg(corners=("actual", "size"), forecast=("forecast", "mean"),
                     actual=("actual", "mean")).reset_index()

    # Backtest the site list: choose with data up to July 2025, score on the next year
    uncertain = corners_on(corners, pipeline.unplaced_corridors(places))
    eligible = eligible_corners(table, inputs[TEST], schools, uncertain)
    rows = []
    for method in test:
        sites = forecast.pick_sites(table, test[method], eligible, N_SITES)
        rows.append({"method": method, "sites": len(sites), "injury_crashes": actual[sites].sum()})
    rows.append({"method": "Random eligible corners", "sites": N_SITES,
                 "injury_crashes": actual[eligible].mean() * N_SITES})
    # The best any list could do, knowing the future
    sites = forecast.pick_sites(table, actual, eligible, N_SITES)
    rows.append({"method": "Perfect foresight", "sites": N_SITES,
                 "injury_crashes": actual[sites].sum()})
    backtest = pd.DataFrame(rows)

    # The list for August 2026 to July 2027, using everything up to July 2026
    latest = forecasts(inputs, counts, [TRAIN, VALIDATE, TEST], NEXT)
    eligible_now = eligible_corners(table, inputs[NEXT], schools, uncertain)
    picks = forecast.pick_sites(table, latest[chosen], eligible_now, N_SITES)
    site_list = table.loc[picks, ["name", "borough", "x", "y"]].reset_index(drop=True)
    site_list.insert(0, "rank", range(1, len(site_list) + 1))
    site_list["injury_crashes_last_3_years"] = inputs[NEXT].loc[picks, "injury_3yr"].to_numpy(int)
    site_list["forecast_next_year"] = latest.loc[picks, chosen].round(2).to_numpy()
    site_list["latitude"], site_list["longitude"] = to_degrees(
        site_list["x"], site_list["y"])
    site_list = site_list.drop(columns=["x", "y"])

    gain = forecast.compare_forecasts(actual, test[chosen], test["Credibility average"])
    weight = forecast.credibility(counts["injury"][[3, 4, 5]])[1]
    facts = {
        "corners": len(table), "chosen_model": chosen, "credibility_weight": weight,
        "gain_over_credibility": gain,
        "test_injury_crashes": int(actual.sum()),
        "share_of_corners_with_none": (actual == 0).mean(),
        "eligible_corners_backtest": int(eligible.sum()),
        "eligible_corners_now": int(eligible_now.sum()),
        "sites_by_borough": site_list["borough"].value_counts().to_dict(),
        "sites_forecast_total": site_list["forecast_next_year"].sum(),
    }
    for name, frame in [("forecast_scores", scores), ("forecast_calibration", calibration),
                        ("site_backtest", backtest), ("site_list", site_list)]:
        pipeline.save_table(frame, name)
        print(name, "\n", frame.head(25).round(3).to_string(), "\n")
    pipeline.save_json(facts, "forecast_facts")
    print(facts)


if __name__ == "__main__":
    main()
