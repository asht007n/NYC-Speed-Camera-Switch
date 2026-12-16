"""Make street names from three different sources agree, and find intersections.

The same corner can be written "NB 3RD AVE @ 41ST ST" on a ticket, "3 AVENUE" and
"41 STREET" in the crash file, and "3 AVE" and "41 ST" on the city street map.
"""

import re

import numpy as np
import pandas as pd

WORDS = {
    "AV": "AVE", "AVENUE": "AVE", "STREET": "ST", "STR": "ST", "SAINT": "ST",
    "PLACE": "PL", "ROAD": "RD", "BOULEVARD": "BLVD", "BL": "BLVD", "BLV": "BLVD",
    "BVD": "BLVD", "BOUL": "BLVD", "PARKWAY": "PKWY", "PKY": "PKWY", "PKWAY": "PKWY",
    "PWKY": "PKWY", "DRIVE": "DR", "LANE": "LN", "COURT": "CT", "TERRACE": "TER",
    "TERR": "TER", "TURNPIKE": "TPKE", "TNPK": "TPKE", "TPK": "TPKE", "TRPK": "TPKE",
    "SOUTHWEST": "SW",
    "EXPRESSWAY": "EXPY", "EXPWY": "EXPY", "EXWY": "EXPY", "EXP": "EXPY",
    "HIGHWAY": "HWY", "SQUARE": "SQ", "PLAZA": "PLZ", "CIRCLE": "CIR",
    "CONC": "CONCOURSE", "BRIDGE": "BR", "BRDG": "BR", "SERVICE": "SR",
    "NORTH": "N", "SOUTH": "S", "EAST": "E", "WEST": "W", "FORT": "FT", "MOUNT": "MT",
    "FREEWAY": "FWY", "BEACH": "BCH", "EXTENSION": "EXT",
    "FIRST": "1", "SECOND": "2", "THIRD": "3", "FOURTH": "4", "FIFTH": "5",
    "SIXTH": "6", "SEVENTH": "7", "EIGHTH": "8", "NINTH": "9", "TENTH": "10",
}

BOROUGHS = {"1": "MN", "2": "BX", "3": "BK", "4": "QN", "5": "ST"}

# Degrees to meters at New York's latitude. Flat-map distances are accurate to
# a small fraction of a percent at the half-kilometer scale used here.
M_PER_DEG_LAT = 111_050
M_PER_DEG_LON = 84_390


# Short forms used on tickets and crash reports
ALIASES = {
    "AVE OF AMERICAS": "AVE OF THE AMERICAS", "6 AVE AVE OF AMER": "AVE OF THE AMERICAS",
    "BREWER BLVD": "GUY R BREWER BLVD", "GUY BREWER BLVD": "GUY R BREWER BLVD",
    "BOYLAND ST": "THOMAS S BOYLAND ST", "VANDERVORT AVE": "VANDERVOORT AVE",
    "DE KALB AVE": "DEKALB AVE", "VANWYCK EXPY": "VAN WYCK EXPY",
    "N CONDUIT BLVD": "N CONDUIT AVE", "S CONDUIT BLVD": "S CONDUIT AVE",
    "FRANKLIN D ROOSEVELT DR": "FDR DR",
}


def clean_street(name):
    """Standard spelling of a street name, or None if there isn't one."""
    if not isinstance(name, str):
        return None
    text = re.sub(r"[.,'\"]", "", name.upper())
    text = re.sub(r"[^A-Z0-9]+", " ", text)
    text = re.sub(r"\b([NSEWB]|BAY|BEACH)(\d+)", r"\1 \2", text)              # E92 -> E 92
    text = re.sub(r"(\d)(ST|ND|RD|TH)(?=\s+[A-Z]|ST\b|AVE?\b|PL\b|RD\b|DR\b)", r"\1 ", text)
    text = " ".join(WORDS.get(word, word) for word in text.split())
    text = re.sub(r"\bMC (?=[A-Z]{3})", "MC", text)
    return ALIASES.get(text, text) or None


def street_key(borough, name):
    """Name used to compare streets: no spaces, and one spelling per borough.

    Tickets often drop spaces (MAINST). Manhattan's 6 Avenue is officially Avenue of
    the Americas, and "B 11 ST" in Queens is Beach 11 Street.
    """
    if not isinstance(name, str):
        return None
    key = name.replace(" ", "")
    if borough == "MN" and key == "6AVE":
        return "AVEOFTHEAMERICAS"
    if borough == "QN" and re.fullmatch(r"B\d+(ST|PL)", key):
        return "BCH" + key[1:]
    return key


def to_meters(latitude, longitude):
    """Project coordinates onto a flat grid measured in meters."""
    x = (np.asarray(longitude, float) + 74.0) * M_PER_DEG_LON
    y = (np.asarray(latitude, float) - 40.7) * M_PER_DEG_LAT
    return np.column_stack([x, y])


def to_degrees(x, y):
    """Undo to_meters. Returns latitude and longitude."""
    return np.asarray(y) / M_PER_DEG_LAT + 40.7, np.asarray(x) / M_PER_DEG_LON - 74.0


def parse_line(wkt):
    """Coordinates of a street segment, as (longitude, latitude) pairs."""
    return [tuple(map(float, pair.split()))
            for pair in re.findall(r"-?\d+\.\d+ \d+\.\d+", wkt)]


def load_segments(path):
    """Street map segments with cleaned names and end points in meters."""
    raw = pd.read_csv(path, dtype=str)
    segments = pd.DataFrame({
        "street": raw["full_street_name"].map(clean_street),
        "borough": raw["boroughcode"].map(BOROUGHS),
        "road_type": raw["rw_type"].astype(int),
        "speed_limit": pd.to_numeric(raw["posted_speed"]),
        "lanes": pd.to_numeric(raw["number_travel_lanes"]),
        "width": pd.to_numeric(raw["streetwidth"]),
        "two_way": (raw["trafdir"] == "TW").astype(int),
    })
    lines = raw["the_geom"].map(parse_line)
    starts = np.array([line[0] for line in lines])
    ends = np.array([line[-1] for line in lines])
    segments[["x1", "y1"]] = to_meters(starts[:, 1], starts[:, 0])
    segments[["x2", "y2"]] = to_meters(ends[:, 1], ends[:, 0])
    return segments


def find_corners(segments, road_types=(1,)):
    """One row per street ending at each corner.

    Segments that meet share an end point. A corner where a divided road crosses
    has several end points close together, so points within 25 meters are merged.
    Road type 1 is a regular street, 2 is a highway and 3 is a bridge.
    """
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    from scipy.spatial import cKDTree

    streets = segments[segments["road_type"].isin(road_types)]
    ends = pd.concat([
        streets.rename(columns={"x1": "x", "y1": "y"}).drop(columns=["x2", "y2"]),
        streets.rename(columns={"x2": "x", "y2": "y"}).drop(columns=["x1", "y1"]),
    ], ignore_index=True)
    ends["x"], ends["y"] = ends["x"].round(0), ends["y"].round(0)
    points = ends[["x", "y"]].drop_duplicates().reset_index(drop=True)
    pairs = cKDTree(points).query_pairs(25, output_type="ndarray")
    graph = coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])),
                       shape=(len(points), len(points)))
    points["corner_id"] = connected_components(graph, directed=False)[1]
    ends = ends.merge(points, on=["x", "y"])
    ends["x"] = ends.groupby("corner_id")["x"].transform("mean")
    ends["y"] = ends.groupby("corner_id")["y"].transform("mean")
    return ends
