"""Turn ticket locations into points on the map.

Fixed cameras are written "NB UTICA AVE @ AVE J": direction, street, cross street.
Mobile units are written as a block ("EB HILLSIDE AV. 235 CT - 242 ST") and move
around, so they are left out.
"""

import re
from difflib import SequenceMatcher

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from cameras.streets import clean_street, street_key

MAX_SPREAD = 150      # meters between two places where the same streets meet
MAX_GAP = 60          # meters between streets that nearly touch
MIN_SIMILARITY = 0.8  # 1.0 is an identical spelling

NEIGHBOR = {"QN": "BK", "BK": "QN", "BX": "MN", "MN": "BX"}

DIRECTION = re.compile(r"^(NB|SB|EB|WB|N/B|S/B|E/B|W/B)\s+")


def join_fields(street_name, intersecting_street):
    """Rebuild the location text.

    The source cuts it after 20 characters and puts the rest in a second field,
    dropping any space at the cut.
    """
    first = street_name if isinstance(street_name, str) else ""
    second = intersecting_street if isinstance(intersecting_street, str) else ""
    return (first.ljust(20) + second).strip()


def split_location(text):
    """(street, cross street) for a fixed camera, or None for a mobile unit."""
    text = DIRECTION.sub("", text.strip().upper())
    if text.count("@") != 1:
        return None
    street, cross = (clean_street(part) for part in text.split("@"))
    return (street, cross) if street and cross else None


class CornerFinder:
    """Look up the corner of two streets, allowing for typos in the tickets."""

    def __init__(self, corners):
        corners = corners.assign(key=[street_key(b, s) for b, s in
                                      zip(corners["borough"], corners["street"])])
        self.ends = {name: group[["x", "y"]].to_numpy()
                     for name, group in corners.groupby(["borough", "key"])}
        names = corners[["corner_id", "borough", "key", "x", "y"]].drop_duplicates()
        pairs = names.merge(names[["corner_id", "key"]], on="corner_id",
                            suffixes=("", "_cross"))
        pairs = pairs[pairs["key"] != pairs["key_cross"]]
        grouped = pairs.groupby(["borough", "key", "key_cross"])
        spread = grouped[["x", "y"]].agg(lambda v: v.max() - v.min()).max(axis=1)
        places = grouped[["x", "y"]].mean()
        # Streets that meet twice, far apart, don't identify one place
        self.repeated = set(places.index[spread > MAX_SPREAD])
        places = places[spread <= MAX_SPREAD]
        self.places = {key: tuple(xy) for key, xy in zip(places.index, places.to_numpy())}
        self.crossings = {}
        for borough, key, cross in self.places:
            self.crossings.setdefault((borough, key), []).append(cross)

    def find(self, borough, street, cross):
        """Return (street key, x, y, how it was matched).

        The street key is the map's spelling. Coordinates are missing if no single
        corner fits.
        """
        street, cross = street_key(borough, street), street_key(borough, cross)
        if (borough, street, cross) in self.repeated:
            return street, np.nan, np.nan, "streets meet twice"
        if (borough, street, cross) in self.places:
            return street, *self.places[borough, street, cross], "exact"
        close = similar(cross, self.crossings.get((borough, street), []))
        if close:
            return street, *self.places[borough, street, close], "spelling"
        close = similar(street, self.crossings.get((borough, cross), []))
        if close:
            return close, *self.places[borough, close, cross], "spelling"
        # Divided roads and plazas: the streets end near each other without touching
        if (borough, street) in self.ends and (borough, cross) in self.ends:
            first, second = self.ends[borough, street], self.ends[borough, cross]
            distance, nearest = cKDTree(second).query(first)
            if distance.min() <= MAX_GAP:
                i = distance.argmin()
                return street, *((first[i] + second[nearest[i]]) / 2), "near miss"
        return street, np.nan, np.nan, "not found"


def similar(name, options):
    """The one option spelled almost like `name`. Any numbers must be identical."""
    digits = re.findall(r"\d+", name)
    options = [o for o in options if re.findall(r"\d+", o) == digits]
    scored = sorted(((SequenceMatcher(None, name, o).ratio(), o) for o in options), reverse=True)
    if not scored or scored[0][0] < MIN_SIMILARITY:
        return None
    if len(scored) > 1 and scored[1][0] == scored[0][0]:
        return None
    return scored[0][1]


def place_cameras(locations, corners):
    """Add coordinates to a table with columns `location` and `borough`."""
    finder = CornerFinder(corners)
    rows = []
    for text, borough in zip(locations["location"], locations["borough"]):
        parts = split_location(text)
        if parts is None:
            rows.append((borough, None, np.nan, np.nan, "mobile"))
            continue
        result = finder.find(borough, *parts)
        # Cameras on a borough line are sometimes filed under the neighbor
        if result[-1] == "not found" and borough in NEIGHBOR:
            other = finder.find(NEIGHBOR[borough], *parts)
            if other[-1] == "exact":
                borough, result = NEIGHBOR[borough], (*other[:-1], "next borough")
        rows.append((borough, *result))
    placed = pd.DataFrame(rows, columns=["map_borough", "street_key", "x", "y", "match"])
    placed["corridor"] = placed["map_borough"] + "|" + placed["street_key"]
    return pd.concat([locations.reset_index(drop=True), placed], axis=1)
