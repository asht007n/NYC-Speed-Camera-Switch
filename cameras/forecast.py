"""Forecast next year's injury crashes at every corner in the city."""

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import PoissonRegressor
from sklearn.metrics import mean_poisson_deviance
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from cameras.design import QUARTER_MILE

MAX_DISTANCE = 150  # meters from a crash to the corner it is counted at
HISTORY = 3         # years of past crashes used as inputs


def corner_table(corners):
    """One row per corner of two or more named streets, with its road features."""
    named = corners[~corners["street"].isin(["UNNAMED ST", "DRIVEWAY", "ALLEY"])
                    & ~corners["street"].str.contains("CONNECTOR")]
    table = named.groupby("corner_id").agg(
        borough=("borough", "first"), x=("x", "first"), y=("y", "first"),
        streets=("street", "nunique"), legs=("street", "size"),
        lanes=("lanes", "max"), width=("width", "max"), speed_limit=("speed_limit", "max"),
        two_way=("two_way", "mean"), name=("street", lambda s: " & ".join(sorted(set(s))[:3])),
    )
    table = table[table["streets"] >= 2].copy()
    for column in ["lanes", "width", "speed_limit"]:
        table[column] = table[column].fillna(table[column].median())
    return table


def yearly_counts(crashes, corner_ids, first="2020-08-01", years=6):
    """Injury crashes per corner (rows) and study year (columns 1, 2, ...)."""
    near = crashes[~crashes["on_highway"] & (crashes["corner_distance"] <= MAX_DISTANCE)]
    start = pd.Timestamp(first)
    months = (near["crash_date"].dt.year - start.year) * 12 + near["crash_date"].dt.month - start.month
    near = near.assign(year=months // 12 + 1)
    near = near[near["year"].between(1, years)]

    def table(rows):
        counts = rows.groupby(["corner_id", "year"]).size().unstack(fill_value=0)
        return counts.reindex(index=corner_ids, columns=range(1, years + 1), fill_value=0)

    injury = near[near["has_injury"]]
    return {"injury": table(injury), "all": table(near),
            "injury_new_hours": table(injury[injury["new_hours"]])}


def cameras_nearby(corner_xy, activity, start, end):
    """Number of camera sites within a quarter mile that issued tickets in a period."""
    active = activity[(activity["month"] >= start) & (activity["month"] < end)]
    sites = active.drop_duplicates("site_id")[["x", "y"]]
    return np.array([len(hits) for hits in
                     cKDTree(sites).query_ball_point(corner_xy, QUARTER_MILE)])


def make_inputs(table, counts, activity, target):
    """Inputs for one target year, using only what was known before it began."""
    past = [target - lag for lag in range(1, HISTORY + 1)]
    injury = counts["injury"]
    x = pd.DataFrame(index=table.index)
    for lag, year in enumerate(past, start=1):
        x[f"injury_lag{lag}"] = injury[year]
    x["injury_3yr"] = injury[past].sum(axis=1)
    x["all_3yr"] = counts["all"][past].sum(axis=1)
    x["new_hours_3yr"] = counts["injury_new_hours"][past].sum(axis=1)
    # Injury crashes at other corners within a quarter mile
    xy = table[["x", "y"]].to_numpy()
    neighbors = cKDTree(xy).sparse_distance_matrix(cKDTree(xy), QUARTER_MILE, output_type="coo_matrix")
    links = neighbors.tocsr()
    links.data[:] = 1
    around = links @ x["injury_3yr"].to_numpy() - x["injury_3yr"].to_numpy() * links.diagonal()
    x["around_3yr"] = around
    x["corners_around"] = np.asarray(links.sum(axis=1)).ravel()
    for column in ["streets", "legs", "lanes", "width", "speed_limit", "two_way"]:
        x[column] = table[column]
    start = pd.Timestamp("2020-08-01") + pd.DateOffset(years=target - 1)
    x["cameras_nearby"] = cameras_nearby(xy, activity, start - pd.DateOffset(years=1), start)
    for borough in ["BK", "BX", "QN", "ST"]:
        x[borough] = (table["borough"] == borough).astype(int)
    return x.astype(float)


def credibility(past_counts):
    """Blend each corner's own average with the city average.

    This is Buhlmann credibility, used in insurance to rate a driver with a short
    record. The weight on a corner's own history is n / (n + k), where k compares
    chance variation within corners to real variation between them.
    """
    n = past_counts.shape[1]
    own = past_counts.mean(axis=1)
    overall = own.mean()
    within = past_counts.var(axis=1, ddof=1).mean()
    between = max(own.var(ddof=1) - within / n, 1e-12)
    weight = n / (n + within / between)
    return weight * own + (1 - weight) * overall, weight


SKEWED = ["injury_lag1", "injury_lag2", "injury_lag3", "injury_3yr", "all_3yr",
          "new_hours_3yr", "around_3yr", "corners_around", "cameras_nearby"]


def log_counts(x):
    """Logs of the count inputs, so a log-link model sees them on its own scale."""
    x = x.copy()
    x[SKEWED] = np.log1p(x[SKEWED])
    return x


class PoissonModel:
    """Poisson regression with a log link, the standard model for claim counts."""

    def fit(self, x, y):
        self.model = make_pipeline(StandardScaler(), PoissonRegressor(alpha=1e-4, max_iter=1000))
        self.model.fit(log_counts(x), y)
        return self

    def predict(self, x):
        return self.model.predict(log_counts(x))


def boosted_trees():
    return HistGradientBoostingRegressor(
        loss="poisson", learning_rate=0.05, max_iter=200, max_leaf_nodes=15,
        min_samples_leaf=200, early_stopping=False, random_state=0)


def score(actual, predicted, share=0.01):
    """How good a forecast is, on three scales that mean something.

    deviance_explained: improvement over giving every corner the same number
    captured: share of crashes that fell at the top 1% of corners by forecast
    actual_to_expected: total crashes divided by total forecast
    """
    actual = np.asarray(actual, float)
    predicted = np.clip(np.asarray(predicted, float), 1e-6, None)
    flat = np.full(len(actual), actual.mean())
    top = np.argsort(-predicted, kind="stable")[:round(share * len(actual))]
    return {
        "deviance_explained": 1 - mean_poisson_deviance(actual, predicted)
        / mean_poisson_deviance(actual, flat),
        "captured": actual[top].sum() / actual.sum(),
        "actual_to_expected": actual.sum() / predicted.sum(),
    }


def compare_forecasts(actual, first, second, n_boot=1000, seed=0):
    """Gain in deviance explained from `second` to `first`, resampling corners."""
    actual = np.asarray(actual, float)

    def deviance(predicted):
        """Each corner's share of the Poisson deviance."""
        mu = np.clip(np.asarray(predicted, float), 1e-6, None)
        logs = np.where(actual > 0, actual * np.log(np.where(actual > 0, actual, 1) / mu), 0)
        return 2 * (logs - actual + mu)

    a, b, flat = deviance(first), deviance(second), deviance(np.full(len(actual), actual.mean()))
    rng = np.random.default_rng(seed)
    gains = []
    for _ in range(n_boot):
        rows = rng.integers(0, len(actual), len(actual))
        gains.append((b[rows].sum() - a[rows].sum()) / flat[rows].sum())
    low, high = np.quantile(gains, [0.025, 0.975])
    return {"gain": (b.sum() - a.sum()) / flat.sum(), "ci_low": low, "ci_high": high}


def pick_sites(table, forecast, eligible, n_sites, spacing=QUARTER_MILE):
    """Take the highest forecasts in order, skipping corners close to one already taken."""
    order = forecast[eligible].sort_values(ascending=False, kind="stable").index
    xy = table[["x", "y"]]
    chosen = []
    for corner in order:
        if len(chosen) == n_sites:
            break
        here = xy.loc[corner].to_numpy()
        if not chosen or np.hypot(*(xy.loc[chosen].to_numpy() - here).T).min() > spacing:
            chosen.append(corner)
    return chosen
