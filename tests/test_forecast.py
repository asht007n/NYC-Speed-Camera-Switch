"""The forecasting pieces on simulated corners whose true crash rates are known."""

import numpy as np
import pandas as pd
import pytest

from cameras import forecast


@pytest.fixture(scope="module")
def simulated():
    """Corners with gamma-distributed true rates and four years of Poisson counts."""
    rng = np.random.default_rng(0)
    rate = rng.gamma(0.5, 1.4, 20_000)
    return rate, pd.DataFrame({year: rng.poisson(rate) for year in range(1, 5)})


def test_credibility_weight_matches_theory(simulated):
    _, counts = simulated
    # For Poisson counts, k = mean rate / variance of rates = (0.5 * 1.4) / (0.5 * 1.4**2)
    _, weight = forecast.credibility(counts[[1, 2, 3]])
    assert weight == pytest.approx(3 / (3 + 1 / 1.4), abs=0.02)


def test_credibility_beats_the_raw_average(simulated):
    _, counts = simulated
    past = counts[[1, 2, 3]]
    blended = forecast.score(counts[4], forecast.credibility(past)[0])
    raw = forecast.score(counts[4], past.mean(axis=1))
    assert blended["deviance_explained"] > raw["deviance_explained"]


def test_score_by_hand():
    actual = np.array([4, 0, 0, 0])
    good = forecast.score(actual, [4, 0, 0, 0], share=0.25)
    assert good["deviance_explained"] == pytest.approx(1, abs=1e-5)
    assert good["captured"] == 1
    flat = forecast.score(actual, [2, 2, 2, 2])
    assert flat["actual_to_expected"] == pytest.approx(0.5)


def test_comparison_finds_the_better_forecast(simulated):
    rate, counts = simulated
    gain = forecast.compare_forecasts(counts[4], rate, np.full(len(rate), rate.mean()), n_boot=200)
    assert gain["ci_low"] > 0
    same = forecast.compare_forecasts(counts[4], rate, rate, n_boot=50)
    assert same["gain"] == 0


def make_table():
    return pd.DataFrame({
        "borough": "QN", "x": [0.0, 100.0, 1000.0], "y": 0.0, "streets": 2, "legs": 4,
        "lanes": 2.0, "width": 40.0, "speed_limit": 25.0, "two_way": 1.0}, index=[7, 8, 9])


def test_inputs_never_use_the_target_year():
    table = make_table()
    base = pd.DataFrame(1, index=table.index, columns=range(1, 7))
    counts = {"injury": base, "all": base, "injury_new_hours": base}
    changed = {name: frame.copy() for name, frame in counts.items()}
    for frame in changed.values():
        frame[[5, 6]] = 999
    months = pd.DataFrame({"site_id": [1, 2], "x": 0.0, "y": 0.0,
                           "month": pd.to_datetime(["2024-07-01", "2024-08-01"])})
    x = forecast.make_inputs(table, counts, months, target=5)
    assert x.equals(forecast.make_inputs(table, changed, months, target=5))
    assert x["injury_3yr"].tolist() == [3, 3, 3]
    assert x["around_3yr"].tolist() == [3, 3, 0]       # the corner itself is not counted
    assert x["cameras_nearby"].tolist() == [1, 1, 0]   # the camera from August is too late


def test_sites_are_spaced_apart():
    forecasts = pd.Series([3.0, 2.0, 1.0], index=[7, 8, 9])
    everyone = pd.Series(True, index=[7, 8, 9])
    assert forecast.pick_sites(make_table(), forecasts, everyone, 2) == [7, 9]
