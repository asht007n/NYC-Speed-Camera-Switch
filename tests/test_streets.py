"""Street names, ticket locations and corner matching on a small made-up map."""

import numpy as np
import pandas as pd
import pytest

from cameras import design, locations, streets


@pytest.mark.parametrize("raw, clean", [
    ("3RD AVE", "3 AVE"), ("3 AVENUE", "3 AVE"), ("E92ND ST", "E 92 ST"),
    ("EAST 92 STREET", "E 92 ST"), ("235THST", "235 ST"), ("AVENUE J", "AVE J"),
    ("BEACH CHANNEL DRIVE", "BCH CHANNEL DR"), ("St. Marks  Place", "ST MARKS PL"),
    ("MC DONALD AVENUE", "MCDONALD AVE"), ("UNION TRPK", "UNION TPKE"), (None, None),
])
def test_clean_street(raw, clean):
    assert streets.clean_street(raw) == clean


def test_street_key_handles_borough_habits():
    assert streets.street_key("MN", "6 AVE") == "AVEOFTHEAMERICAS"
    assert streets.street_key("BK", "6 AVE") == "6AVE"
    assert streets.street_key("QN", "B 11 ST") == "BCH11ST"


def test_distances_are_right_for_new_york():
    # One minute of latitude is one nautical mile, 1,852 meters
    a, b = streets.to_meters([40.70, 40.70 + 1 / 60], [-73.9, -73.9])
    assert np.hypot(*(b - a)) == pytest.approx(1852, rel=0.003)
    latitude, longitude = streets.to_degrees(*a)
    assert (latitude, longitude) == pytest.approx((40.70, -73.9))


def test_location_text_is_rebuilt_from_two_fields():
    assert locations.join_fields("SB ROCKAWAY PKWY @ A", "VE J") == "SB ROCKAWAY PKWY @ AVE J"
    assert locations.join_fields("EB 14TH AVE @ 146TH", "ST") == "EB 14TH AVE @ 146TH ST"
    assert locations.split_location("SB ROCKAWAY PKWY @ AVE J") == ("ROCKAWAY PKWY", "AVE J")
    assert locations.split_location("EB HILLSIDE AV. 235 CT - 242 ST") is None


@pytest.fixture
def corners():
    """MAIN ST crosses THIERIOT AVE and 5 AVE. LOOP RD meets MAIN ST twice."""
    def segment(street, x1, y1, x2, y2):
        return {"street": street, "borough": "BX", "road_type": 1, "speed_limit": 25, "lanes": 2,
                "width": 30, "two_way": 1, "x1": x1, "y1": y1, "x2": x2, "y2": y2}
    return streets.find_corners(pd.DataFrame([
        segment("MAIN ST", 0, 0, 500, 0), segment("MAIN ST", 500, 0, 1000, 0),
        segment("THIERIOT AVE", 0, 0, 0, 300), segment("5 AVE", 500, 0, 500, 300),
        segment("LOOP RD", 0, 0, 500, 900), segment("LOOP RD", 500, 900, 1000, 0),
    ]))


def test_corner_matching(corners):
    finder = locations.CornerFinder(corners)
    assert finder.find("BX", "MAIN ST", "5 AVE") == ("MAINST", 500, 0, "exact")
    assert finder.find("BX", "MAINST", "THERIOT AVE") == ("MAINST", 0, 0, "spelling")
    assert finder.find("BX", "MAIN ST", "LOOP RD")[-1] == "streets meet twice"
    # A different number is a different street, however similar it looks
    assert finder.find("BX", "MAIN ST", "6 AVE")[-1] == "not found"


def test_highways_are_streets_with_mostly_fast_limited_access_road():
    roads = pd.DataFrame({
        "street": ["BIG EXPY", "BIG EXPY", "MAIN ST"], "road_type": [2, 1, 1],
        "speed_limit": [50, 25, 25], "x1": 0.0, "y1": 0.0, "x2": [900.0, 100.0, 500.0], "y2": 0.0})
    assert design.highway_names(roads) == {"BIG EXPY"}


def test_house_numbers_are_removed():
    assert design.strip_house_number("52-34     LITTLE NECK PARKWAY") == "LITTLE NECK PARKWAY"
    assert design.strip_house_number("BROADWAY") == "BROADWAY"
