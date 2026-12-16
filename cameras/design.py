"""Sort crashes into camera and comparison stretches of the same streets.

The comparison follows the city's own report: a camera stretch is within a quarter
mile of a camera on the same street, and the comparison is the rest of that street,
more than a quarter mile from any camera.
"""

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from cameras.streets import clean_street, street_key, to_meters

QUARTER_MILE = 402.3  # meters
SWITCH = pd.Timestamp("2022-08-01")


def highway_names(segments):
    """Streets that are mostly limited-access road, where these cameras don't apply."""
    roads = segments[segments["road_type"].isin([1, 2])].copy()
    roads["length"] = np.hypot(roads["x1"] - roads["x2"], roads["y1"] - roads["y2"])
    roads["highway_length"] = roads["length"] * (roads["road_type"] == 2)
    by_name = roads.groupby("street").agg(
        length=("length", "sum"), highway=("highway_length", "sum"),
        speed=("speed_limit", "median"),
    )
    mostly_highway = by_name["highway"] / by_name["length"] > 0.45
    fast = (by_name["speed"] >= 40) | by_name.index.str.contains("EXPY")
    return set(by_name.index[mostly_highway & fast])


def strip_house_number(address):
    """'52-34     LITTLE NECK PARKWAY' becomes 'LITTLE NECK PARKWAY'."""
    if not isinstance(address, str):
        return None
    number, _, street = address.strip().partition(" ")
    return street.strip() if number[:1].isdigit() and street.strip() else address


def add_streets(crashes, corners, highways):
    """Add cleaned street names, the nearest corner and its borough."""
    crashes = crashes.copy()
    on_street = crashes["on_street_name"].map(clean_street)
    address = crashes["off_street_name"].map(strip_house_number).map(clean_street)
    crashes["street"] = on_street.fillna(address)
    crashes["cross"] = crashes["cross_street_name"].map(clean_street)
    crashes[["x", "y"]] = to_meters(crashes["latitude"], crashes["longitude"])
    points = corners.drop_duplicates("corner_id")
    distance, nearest = cKDTree(points[["x", "y"]]).query(crashes[["x", "y"]])
    crashes["corner_id"] = points["corner_id"].to_numpy()[nearest]
    crashes["borough"] = points["borough"].to_numpy()[nearest]
    crashes["corner_distance"] = distance
    for name in ["street", "cross"]:
        keys = [street_key(b, s) for b, s in zip(crashes["borough"], crashes[name])]
        crashes[f"{name}_corridor"] = crashes["borough"] + "|" + pd.Series(keys, crashes.index)
    crashes["on_highway"] = crashes["street"].isin(highways)
    return crashes


def camera_sites(activity, start, switch, end, min_share=10 / 12):
    """Cameras that were working steadily on both sides of the switch date.

    `activity` has one row per site and month with tickets. A site counts as steady
    if it issued tickets in at least 10 of every 12 months before and after.
    """
    inside = activity[(activity["month"] >= start) & (activity["month"] < end)]
    before = inside["month"] < switch
    sites = inside.groupby("site_id").agg(
        corridor=("corridor", "first"), x=("x", "first"), y=("y", "first"))
    n_before = len(pd.date_range(start, switch, freq="MS", inclusive="left"))
    n_after = len(pd.date_range(switch, end, freq="MS", inclusive="left"))
    share_before = inside[before].groupby("site_id")["month"].nunique() / n_before
    share_after = inside[~before].groupby("site_id")["month"].nunique() / n_after
    steady = np.minimum(share_before.reindex(sites.index).fillna(0),
                        share_after.reindex(sites.index).fillna(0)) >= min_share - 1e-9
    return sites.assign(steady=steady)


def label_stretches(crashes, sites, skip_corridors=(), near=QUARTER_MILE, far=QUARTER_MILE):
    """Label each crash 'camera', 'comparison' or neither.

    'camera' means within `near` meters of a steady camera on the same street, and
    'comparison' means more than `far` meters from every camera on that street.

    A crash at a corner can belong to either street. It is assigned to the one with
    the closest camera. Crashes near a camera that wasn't steady are dropped, and so
    are whole streets with a camera that couldn't be placed on the map.
    """
    best = pd.DataFrame({
        "corridor": None, "steady": np.inf, "any": np.inf}, index=crashes.index)
    trees = {}
    for corridor, group in sites.groupby("corridor"):
        steady = group[group["steady"]]
        if len(steady) and corridor not in skip_corridors:
            trees[corridor] = cKDTree(group[["x", "y"]]), cKDTree(steady[["x", "y"]])
    for column in ["street_corridor", "cross_corridor"]:
        for name, rows in crashes.groupby(column).groups.items():
            if name not in trees:
                continue
            any_tree, steady_tree = trees[name]
            xy = crashes.loc[rows, ["x", "y"]]
            to_any = any_tree.query(xy)[0]
            to_steady = steady_tree.query(xy)[0]
            closer = to_any < best.loc[rows, "any"].to_numpy()
            hit = rows[closer]
            best.loc[hit, "corridor"] = name
            best.loc[hit, "any"] = to_any[closer]
            best.loc[hit, "steady"] = to_steady[closer]
    group = np.select(
        [best["steady"] <= near, best["any"] > far],
        ["camera", "comparison"], default="dropped",
    )
    labels = pd.Series(group, index=crashes.index).where(best["corridor"].notna())
    return crashes.assign(corridor=best["corridor"], group=labels)
