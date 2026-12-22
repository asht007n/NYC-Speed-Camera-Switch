"""Draw the charts from the saved result tables."""

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.collections
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cameras import pipeline, streets
from cameras.download import DATA, ROOT

FIGURES = ROOT / "figures"
BLUE, ORANGE, INK, MUTED, GRID = "#257de0", "#f47230", "#191919", "#666666", "#e4e4e4"
CITY, TRIPLE = "camera vs comparison, new hours", "triple difference"

plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": MUTED, "axes.titlesize": 11,
    "axes.titlelocation": "left", "axes.titlecolor": INK, "xtick.color": MUTED,
    "ytick.color": MUTED, "text.color": INK, "axes.spines.top": False,
    "axes.spines.right": False, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
    "axes.axisbelow": True, "savefig.dpi": 180,
})


def read(name):
    return pd.read_csv(pipeline.RESULTS / f"{name}.csv")


def save(fig, name, title):
    fig.suptitle(title, x=0.01, ha="left", fontsize=13, fontweight="bold")
    fig.tight_layout()
    fig.savefig(FIGURES / name)
    plt.close(fig)


def intervals(ax, rows, y, color, label=None, marker="o"):
    """Points with 95% intervals, in percent."""
    ax.hlines(y, rows["ci_low"] * 100, rows["ci_high"] * 100, color=color, lw=2)
    ax.scatter(rows["change"] * 100, y, color=color, s=44, zorder=3, marker=marker,
               edgecolor="white", label=label)


def switch_check():
    table = read("switch_check")
    month = pd.to_datetime(table["month"])
    thousands = table["new_hours_tickets"] / 1000
    fig, ax = plt.subplots(figsize=(9, 3.6))
    ax.bar(month, thousands, width=24, color=BLUE)
    ax.axvline(pd.Timestamp("2022-07-17"), color=INK, lw=1, ls="--")
    ax.annotate("August 1, 2022:\ncameras go 24/7", (pd.Timestamp("2022-07-01"), thousands.max()),
                ha="right", va="top", xytext=(-4, 0), textcoords="offset points")
    ax.set_ylabel("Tickets per month (thousands)")
    ax.xaxis.set_major_locator(mdates.YearLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.grid(axis="x", visible=False)
    save(fig, "01_switch.png",
         "Night and weekend tickets jumped from almost none to 384,000 in a month")


def main_effect():
    table = read("effect_main").set_index("design")
    rows = [
        (CITY, "Camera vs comparison stretches,\nnew hours (close to the city's method)", BLUE),
        ("camera vs comparison, old hours",
         "Camera vs comparison stretches,\nold hours (should be near zero)", MUTED),
        ("new vs old hours, camera streets", "New vs old hours,\ncamera stretches only", BLUE),
        (TRIPLE, "All comparisons combined\n(main estimate)", ORANGE),
    ]
    fig, ax = plt.subplots(figsize=(9, 3.9))
    for y, (design, _, color) in zip(range(len(rows), 0, -1), rows):
        r = table.loc[[design]]
        intervals(ax, r, [y], color)
        ax.annotate(f"{r['change'].iloc[0]:+.1%}".replace("-", "\u2212"),
                    (r["change"].iloc[0] * 100, y), xytext=(0, 9),
                    textcoords="offset points", ha="center")
    ax.axvline(0, color=INK, lw=1)
    ax.set_yticks(range(len(rows), 0, -1), [label for _, label, _ in rows])
    ax.set_ylim(0.5, len(rows) + 0.6)
    ax.set_xlabel("Change in injury crashes after the switch, with 95% interval (%)")
    ax.grid(axis="y", visible=False)
    save(fig, "02_main_effect.png", "The estimates point to fewer injury crashes in the new hours")


def sensitivity():
    checks = read("effect_checks")
    main = read("effect_main").assign(check="Main setup")
    table = pd.concat([main, checks])
    order = ["Main setup", "People injured", "All reported crashes", "Nights only",
             "Weekend days only", "Within an eighth of a mile", "Comparison far from all cameras",
             "Two years each side", "Fake switch, August 2021", "Fake switch, August 2023"]
    y = {check: len(order) - i - (0.6 if check.startswith("Fake") else 0)
         for i, check in enumerate(order)}
    fig, ax = plt.subplots(figsize=(9, 5.8))
    for design, color, shift, label, marker in [
        (CITY, BLUE, 0.15, "Camera vs comparison, new hours", "o"),
        (TRIPLE, ORANGE, -0.15, "All comparisons combined", "D"),
    ]:
        rows = table[table["design"] == design].set_index("check").loc[order]
        intervals(ax, rows, [y[c] + shift for c in order], color, label, marker)
    ax.axvline(0, color=INK, lw=1)
    ax.axhline(2.2, color=GRID, lw=1.5)
    ax.set_yticks([y[c] for c in order], order)
    ax.set_xlabel("Change in crashes, with 95% interval (%)")
    ax.grid(axis="y", visible=False)
    ax.legend(frameon=False, loc="upper left", bbox_to_anchor=(0, 1.08), ncol=2)
    save(fig, "03_sensitivity.png", "The direction holds up; the size and certainty vary")


def by_quarter():
    table = read("effect_by_quarter")
    # Quarter 0 is August to October 2022, plotted at its middle
    dates = [pd.Timestamp("2022-09-15") + pd.DateOffset(months=3 * int(q))
             for q in table["quarter"]]
    fig, ax = plt.subplots(figsize=(9, 3.8))
    before = table["quarter"] < 0
    for rows, color, label in [(before, MUTED, "Before the switch"), (~before, ORANGE, "After")]:
        when = [d for d, keep in zip(dates, rows) if keep]
        ax.vlines(when, table.loc[rows, "ci_low"] * 100, table.loc[rows, "ci_high"] * 100,
                  color=color, lw=2)
        ax.scatter(when, table.loc[rows, "change"] * 100, color=color, s=44, zorder=3,
                   edgecolor="white", label=label)
    ax.axhline(0, color=INK, lw=1)
    ax.axvline(pd.Timestamp("2022-08-01"), color=INK, lw=1, ls="--")
    ax.set_ylabel("Change vs the year before (%)")
    ax.grid(axis="x", visible=False)
    ax.legend(frameon=False, ncol=2, loc="upper right")
    save(fig, "04_by_quarter.png",
         "Quarter by quarter: below zero after the switch, but noisy before it")


def forecast_quality():
    scores, groups = read("forecast_scores"), read("forecast_calibration")
    fig, (left, right) = plt.subplots(1, 2, figsize=(10, 4), width_ratios=[1.25, 1])
    test = scores[scores["stage"] == "test"].set_index("method")
    methods = ["Credibility average", "Poisson regression", "Boosted trees"]
    values = test.loc[methods, "deviance_explained"] * 100
    bars = left.barh(methods, values, height=0.5, color=[MUTED, BLUE, ORANGE])
    left.bar_label(bars, fmt="%.0f%%", padding=4, color=INK)
    left.invert_yaxis()
    left.set_xlim(0, 60)
    left.set_title("Variation between corners explained (%)")
    left.grid(axis="y", visible=False)
    top = groups[["forecast", "actual"]].max().max() * 1.15
    right.plot([0.1, top], [0.1, top], color=MUTED, lw=1, ls="--")
    right.scatter(groups["forecast"], groups["actual"], color=ORANGE, s=48,
                  edgecolor="white", zorder=3)
    right.set_xscale("log")
    right.set_yscale("log")
    ticks = [0.1, 0.3, 1, 3, 10]
    right.set_xticks(ticks, ticks)
    right.set_yticks(ticks, ticks)
    right.minorticks_off()
    right.set_xlabel("Forecast injury crashes per corner")
    right.set_ylabel("Actual")
    right.set_title("Forecast vs actual, ten groups of corners")
    save(fig, "05_forecast.png",
         "Forecasts for August 2025 to July 2026, a year the model never saw")


def site_map():
    sites = read("site_list")
    _, _, _, activity, segments, _ = pipeline.build(DATA)
    recent = activity[activity["month"] >= "2025-08-01"].drop_duplicates("site_id")
    roads = segments[segments["road_type"].isin([1, 2, 3])]
    fig, ax = plt.subplots(figsize=(8.5, 8.5))
    lines = np.stack([roads[["x1", "y1"]].to_numpy(), roads[["x2", "y2"]].to_numpy()], axis=1)
    ax.add_collection(matplotlib.collections.LineCollection(
        lines, colors="#dcdcdc", linewidths=0.35, rasterized=True))
    ax.scatter(recent["x"], recent["y"], s=7, color=BLUE, label="Existing camera site")
    xy = streets.to_meters(sites["latitude"], sites["longitude"])
    ax.scatter(xy[:, 0], xy[:, 1], s=34, color=ORANGE, edgecolor="white", linewidth=0.7,
               label="Candidate site", zorder=3)
    ax.autoscale_view()
    ax.set_aspect("equal")
    ax.axis("off")
    ax.legend(frameon=False, loc="upper left", fontsize=11, markerscale=1.5)
    save(fig, "06_candidate_sites.png",
         "100 corners with high forecasts, a school nearby and no camera")


def main():
    FIGURES.mkdir(exist_ok=True)
    switch_check()
    main_effect()
    sensitivity()
    by_quarter()
    forecast_quality()
    site_map()


if __name__ == "__main__":
    main()
