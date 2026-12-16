"""Did crashes fall when the cameras started running nights and weekends?

The main comparison was fixed before estimating it: injury crashes, one year on each
side of August 1, 2022, using the triple difference. The other rows test how much the
answer depends on those choices.
"""

import sys
from pathlib import Path

import pandas as pd
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cameras import design, effects, pipeline

MAIN = ("2021-08-01", "2022-08-01", "2023-08-01")
CITY = "camera vs comparison, new hours"
TRIPLE = "triple difference"


def window(dates):
    return tuple(pd.Timestamp(date) for date in dates)


def all_designs(counts, **labels):
    """One row per design."""
    return [{**labels, "design": name, **effects.estimate(counts, name)}
            for name in effects.DESIGNS]


def far_from_any_camera(crashes, sites):
    """More than a quarter mile from every camera, whatever street it is on."""
    distance, _ = cKDTree(sites[["x", "y"]]).query(crashes[["x", "y"]])
    return distance > design.QUARTER_MILE


def main():
    _, crashes, places, activity, _, _ = pipeline.build()
    activity = pipeline.street_cameras(activity)
    start, switch, end = window(MAIN)
    sites = design.camera_sites(activity, start, switch, end)

    # Power, from crashes before the switch: pretend it happened a year early
    early = pipeline.label(crashes, places, sites, "2020-08-01", "2022-08-01")
    fake = window(("2020-08-01", "2021-08-01", "2022-08-01"))
    fake_counts = effects.count_cells(early, *fake)
    power = pd.DataFrame([
        {"design": name, "se": effects.estimate(fake_counts, name)["se"]}
        for name in effects.DESIGNS])
    power["detectable_drop"] = effects.detectable_drop(power["se"])

    # Main estimate
    labelled = pipeline.label(crashes, places, sites, start, end)
    counts = effects.count_cells(labelled, start, switch, end)
    cells = counts.sum().rename("injury_crashes").rename_axis(["group", "hours", "period"])
    results = pd.DataFrame(all_designs(counts))

    # What each estimate implies in crashes per year on the camera stretches.
    # Without the switch, the "after" count would have been after / (1 + change).
    after = cells["camera", "new", "after"]
    avoided = results[["design"]].assign(
        crashes_avoided=after / (1 + results["change"]) - after,
        low=after / (1 + results["ci_high"]) - after,
        high=after / (1 + results["ci_low"]) - after)
    avoided = avoided[avoided["design"].isin([CITY, TRIPLE])]

    # Sensitivity checks
    rows = []
    for outcome, label in [("injured", "People injured"), ("any_crash", "All reported crashes")]:
        labelled["any_crash"] = True
        rows += all_designs(effects.count_cells(labelled, start, switch, end, outcome), check=label)

    old = ~labelled["new_hours"]
    night = (labelled["hour"] >= 22) | (labelled["hour"] < 6)
    rows += all_designs(effects.count_cells(labelled[old | night], start, switch, end),
                        check="Nights only")
    rows += all_designs(effects.count_cells(labelled[old | ~night], start, switch, end),
                        check="Weekend days only")

    tight = pipeline.label(crashes, places, sites, start, end, near=design.QUARTER_MILE / 2)
    rows += all_designs(effects.count_cells(tight, start, switch, end),
                        check="Within an eighth of a mile")
    isolated = labelled[(labelled["group"] != "comparison") | far_from_any_camera(labelled, sites)]
    rows += all_designs(effects.count_cells(isolated, start, switch, end),
                        check="Comparison far from all cameras")

    for check, dates in [
        ("Two years each side", ("2020-08-01", "2022-08-01", "2024-08-01")),
        ("Fake switch, August 2021", ("2020-08-01", "2021-08-01", "2022-08-01")),
        ("Fake switch, August 2023", ("2022-08-01", "2023-08-01", "2024-08-01")),
    ]:
        dates = window(dates)
        other_sites = design.camera_sites(activity, *dates)
        other = pipeline.label(crashes, places, other_sites, dates[0], dates[2])
        rows += all_designs(effects.count_cells(other, *dates), check=check)
    checks = pd.DataFrame(rows)

    # Quarter by quarter, two years each side, with the main set of cameras
    longer = pipeline.label(crashes, places, sites, "2020-08-01", "2024-08-01")
    path = effects.quarterly_path(longer, switch, -8, 7)

    facts = {
        "steady_camera_sites": int(sites["steady"].sum()),
        "streets": len(counts),
        "injury_crashes": int(counts.to_numpy().sum()),
        "camera_stretch_new_hours_before": int(cells["camera", "new", "before"]),
    }
    pipeline.save_table(power, "power")
    pipeline.save_table(cells.astype(int).reset_index(), "effect_counts")
    pipeline.save_table(results, "effect_main")
    pipeline.save_table(avoided, "crashes_avoided")
    pipeline.save_table(checks, "effect_checks")
    pipeline.save_table(path, "effect_by_quarter")
    pipeline.save_json(facts, "effect_facts")

    print(facts, "\n", power, "\n", cells, "\n", results.round(3).to_string(),
          "\n", avoided.round(0))
    print(checks[checks["design"].isin([CITY, TRIPLE])].round(3).to_string())
    print(path.round(3).to_string())


if __name__ == "__main__":
    main()
