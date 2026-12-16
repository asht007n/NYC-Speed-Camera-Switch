"""Estimate the change in crashes, with uncertainty from whole streets.

Everything here is a ratio of crash counts. Cells are indexed by

    group (camera, comparison) x hours (new, old) x period (before, after)
"""

import numpy as np
import pandas as pd
from scipy import stats

CELLS = [(g, h, p) for g in ["camera", "comparison"]
         for h in ["new", "old"] for p in ["before", "after"]]

# Each design is a set of +1 and -1 weights on the log counts
DESIGNS = {
    # new hours, camera vs comparison streets: the city's comparison
    "camera vs comparison, new hours": {
        ("camera", "new"): 1, ("comparison", "new"): -1},
    # the same for hours when cameras were already on, which should not move
    "camera vs comparison, old hours": {
        ("camera", "old"): 1, ("comparison", "old"): -1},
    # new vs old hours on camera streets only
    "new vs old hours, camera streets": {
        ("camera", "new"): 1, ("camera", "old"): -1},
    # all three comparisons at once
    "triple difference": {
        ("camera", "new"): 1, ("comparison", "new"): -1,
        ("camera", "old"): -1, ("comparison", "old"): 1},
}


def count_cells(crashes, start, switch, end, outcome="has_injury"):
    """Crash counts by street (rows) and cell (columns)."""
    used = crashes[crashes["group"].isin(["camera", "comparison"])
                   & (crashes["crash_date"] >= start) & (crashes["crash_date"] < end)]
    keys = [used["corridor"], used["group"],
            np.where(used["new_hours"], "new", "old"),
            np.where(used["crash_date"] < switch, "before", "after")]
    counts = used[outcome].astype(float).groupby(keys).sum().unstack([1, 2, 3], fill_value=0)
    return counts.reindex(columns=pd.MultiIndex.from_tuples(CELLS), fill_value=0).fillna(0)


def log_effect(totals, design):
    """Log ratio for one design. `totals` has the eight cells in its last axis."""
    logs = np.log(totals)
    effect = 0
    for (group, hours), sign in DESIGNS[design].items():
        after = CELLS.index((group, hours, "after"))
        before = CELLS.index((group, hours, "before"))
        effect = effect + sign * (logs[..., after] - logs[..., before])
    return effect


def bootstrap_effects(counts, n_boot=10_000, seed=0):
    """Resample whole streets and recompute the eight totals each time.

    Crashes on one street rise and fall together, so streets are the unit that is
    resampled, not single crashes.
    """
    rng = np.random.default_rng(seed)
    table = counts.to_numpy(float)
    n = len(table)
    weights = rng.multinomial(n, np.full(n, 1 / n), size=n_boot)
    return weights @ table


def estimate(counts, design, n_boot=10_000, seed=0):
    """Percent change with a 95% interval and a two-sided p-value."""
    point = log_effect(counts.to_numpy(float).sum(axis=0), design)
    draws = log_effect(bootstrap_effects(counts, n_boot, seed), design)
    se = draws.std(ddof=1)
    low, high = np.quantile(draws, [0.025, 0.975])
    return {
        "change": np.expm1(point), "ci_low": np.expm1(low), "ci_high": np.expm1(high),
        "log_effect": point, "se": se, "p_value": 2 * stats.norm.sf(abs(point / se)),
    }


def detectable_drop(se, power=0.80, alpha=0.05):
    """Smallest percent drop that would be found with the given power."""
    z = stats.norm.ppf(1 - alpha / 2) + stats.norm.ppf(power)
    return -np.expm1(-z * se)


def quarterly_path(crashes, switch, first, last, n_boot=2000, seed=0):
    """Triple comparison for each quarter, relative to the year before the switch.

    Each value is the new-to-old-hours ratio on camera streets divided by the same
    ratio on comparison streets, so 0% means no change from that base year.
    """
    used = crashes[crashes["group"].isin(["camera", "comparison"]) & crashes["has_injury"]]
    months = ((used["crash_date"].dt.year - switch.year) * 12
              + used["crash_date"].dt.month - switch.month)
    quarter = months // 3
    used = used.assign(quarter=quarter)[quarter.between(first, last)]
    hours = np.where(used["new_hours"], "new", "old")
    counts = used.groupby(["corridor", "group", hours, "quarter"]).size()
    counts = counts.unstack([1, 2, 3], fill_value=0).sort_index(axis=1)
    quarters = list(range(first, last + 1))
    order = [(g, h, q) for g in ["camera", "comparison"] for h in ["new", "old"] for q in quarters]
    table = counts.reindex(columns=pd.MultiIndex.from_tuples(order), fill_value=0).fillna(0)

    def path(totals):
        cells = totals.reshape(-1, 4, len(quarters))
        base = cells[:, :, [quarters.index(q) for q in (-4, -3, -2, -1)]].sum(axis=2)
        ratio = np.log(cells) - np.log(base)[:, :, None]
        return ratio[:, 0] - ratio[:, 1] - ratio[:, 2] + ratio[:, 3]

    point = path(table.to_numpy(float).sum(axis=0)[None])[0]
    draws = path(bootstrap_effects(table, n_boot, seed))
    low, high = np.quantile(draws, [0.025, 0.975], axis=0)
    return pd.DataFrame({"quarter": quarters, "change": np.expm1(point),
                         "ci_low": np.expm1(low), "ci_high": np.expm1(high)})
