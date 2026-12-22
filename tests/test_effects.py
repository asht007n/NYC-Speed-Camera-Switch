"""The design and the estimates, checked by hand, by simulation and by regression."""

import numpy as np
import pandas as pd
import pytest
import statsmodels.api as sm

from cameras import design, effects

START, SWITCH, END = map(pd.Timestamp, ("2021-08-01", "2022-08-01", "2023-08-01"))


def test_camera_sites_need_ten_months_on_each_side():
    months = pd.date_range(START, END, freq="MS", inclusive="left")
    activity = pd.concat([
        pd.DataFrame({"site_id": 1, "month": months}),
        pd.DataFrame({"site_id": 2, "month": months[:20]}),      # 8 months after
        pd.DataFrame({"site_id": 3, "month": months[2:22]}),     # 10 months on each side
    ]).assign(corridor="QN|MAINST", x=0.0, y=0.0)
    steady = design.camera_sites(activity, START, SWITCH, END)["steady"]
    assert steady.to_dict() == {1: True, 2: False, 3: True}


def test_crashes_are_labelled_by_distance_along_the_same_street():
    sites = pd.DataFrame({
        "corridor": ["QN|MAINST", "QN|MAINST", "QN|LOSTST"], "x": [0.0, 3000.0, 0.0], "y": 0.0,
        "steady": [True, False, True]})
    crashes = pd.DataFrame({
        "street_corridor": ["QN|MAINST", "QN|MAINST", "QN|MAINST",
                            "QN|SIDEST", "QN|SIDEST", "QN|LOSTST"],
        "cross_corridor": [None, None, None, None, "QN|MAINST", None],
        "x": [100.0, 1500.0, 3100.0, 100.0, 100.0, 10.0], "y": 0.0})
    labels = design.label_stretches(crashes, sites, skip_corridors={"QN|LOSTST"})["group"]
    assert labels.iloc[:3].tolist() == ["camera", "comparison", "dropped"]
    assert pd.isna(labels.iloc[3])       # another street, even though it is close
    assert labels.iloc[4] == "camera"    # at the corner with the camera street
    assert pd.isna(labels.iloc[5])       # the street has a camera that wasn't placed


def simulate(streets=400, true_change=-0.20, seed=0):
    """Counts with busy and quiet streets, shared trends and a known effect."""
    rng = np.random.default_rng(seed)
    size = rng.gamma(2, 4, streets)
    rate = {("camera", "new"): 1.0, ("camera", "old"): 1.6,
            ("comparison", "new"): 1.2, ("comparison", "old"): 1.9}
    columns = {}
    for group, hours, period in effects.CELLS:
        mean = size * rate[group, hours]
        if period == "after":
            mean = mean * (1.05 if hours == "old" else 0.95)
            if (group, hours) == ("camera", "new"):
                mean = mean * (1 + true_change)
        columns[group, hours, period] = rng.poisson(mean)
    return pd.DataFrame(columns)


def test_triple_difference_by_hand():
    # Camera new hours halve while the other three comparisons double or stay flat
    totals = np.array([100, 50, 100, 100, 100, 200, 100, 100.0])
    assert np.exp(effects.log_effect(totals, "triple difference")) == pytest.approx(0.25)
    hours_only = effects.log_effect(totals, "new vs old hours, camera streets")
    assert np.exp(hours_only) == pytest.approx(0.5)


def test_known_effect_is_recovered():
    result = effects.estimate(simulate(), "triple difference", n_boot=2000)
    assert result["ci_low"] < -0.20 < result["ci_high"]
    assert result["change"] == pytest.approx(-0.20, abs=0.06)


def test_interval_covers_the_truth_about_95_percent_of_the_time():
    hits = []
    for seed in range(300):
        r = effects.estimate(simulate(150, -0.10, seed), "triple difference", n_boot=400)
        hits.append(r["ci_low"] < -0.10 < r["ci_high"])
    assert np.mean(hits) == pytest.approx(0.95, abs=0.04)


def test_matches_poisson_regression_with_clustered_errors():
    counts = simulate()
    long = counts.stack([0, 1, 2]).rename("n").reset_index()
    long.columns = ["street", "group", "hours", "period", "n"]
    cam = long["group"] == "camera"
    new = long["hours"] == "new"
    post = long["period"] == "after"
    x = np.column_stack([np.ones(len(long)), cam, new, post, cam & new, cam & post, new & post,
                         cam & new & post]).astype(float)
    fit = sm.GLM(long["n"], x, family=sm.families.Poisson()).fit(
        cov_type="cluster", cov_kwds={"groups": long["street"]})
    ours = effects.estimate(counts, "triple difference")
    assert ours["log_effect"] == pytest.approx(fit.params.iloc[-1], abs=1e-6)
    assert ours["se"] == pytest.approx(fit.bse.iloc[-1], rel=0.08)


def test_detectable_drop():
    # 2.8016 standard errors of 0.04 on the log scale
    assert effects.detectable_drop(0.04) == pytest.approx(1 - np.exp(-0.112064), abs=1e-5)


def test_quarterly_path_is_zero_when_nothing_changes():
    dates = pd.date_range("2020-08-15", "2024-07-15", freq="MS") + pd.Timedelta(days=9)
    rows = [{"corridor": f"S{s}", "group": g, "new_hours": h, "crash_date": d, "has_injury": True}
            for s in range(5) for g in ["camera", "comparison"] for h in [True, False]
            for d in dates]
    path = effects.quarterly_path(pd.DataFrame(rows), SWITCH, -4, 3, n_boot=50)
    assert path["change"].to_numpy() == pytest.approx(0, abs=1e-9)
