"""Load the raw extracts and build the tables that every step uses."""

import json

import duckdb

from cameras import design, locations, streets
from cameras.download import DATA, ROOT

SQL = ROOT / "sql"
RESULTS = ROOT / "results"
TICKET_BOROUGHS = {"NY": "MN"}  # two locations use a county code instead


def connect(folder=DATA):
    """In-memory DuckDB database with the raw crash and ticket files loaded."""
    con = duckdb.connect()
    for table, name in [("raw_crashes", "nyc_crashes"), ("raw_tickets", "nyc_camera_tickets")]:
        path = (folder / f"{name}.csv.gz").as_posix()
        con.execute(f"CREATE TABLE {table} AS "
                    f"SELECT * FROM read_csv('{path}', all_varchar = true, header = true)")
    return con


def run_sql(con, filename):
    return con.execute((SQL / filename).read_text())


def build(folder=DATA):
    """Return the database, crashes, camera locations, camera activity and the map."""
    con = connect(folder)
    segments = streets.load_segments(folder / "nyc_centerline.csv.gz")
    corners = streets.find_corners(segments)
    highways = design.highway_names(segments)

    run_sql(con, "01_crashes.sql")
    crashes = con.execute("SELECT * FROM crashes ORDER BY collision_id").df()
    crashes = design.add_streets(crashes, corners, highways)

    tickets = con.execute("SELECT * FROM raw_tickets").df()
    tickets["location"] = [locations.join_fields(a, b) for a, b in
                           zip(tickets["street_name"], tickets["intersecting_street"])]
    places = tickets.groupby(["location", "violation_county"], as_index=False).agg(
        tickets=("tickets", lambda s: s.astype(int).sum()), months=("month", "nunique"))
    places["borough"] = places["violation_county"].replace(TICKET_BOROUGHS)
    places = locations.place_cameras(places, streets.find_corners(segments, (1, 2, 3)))
    places["on_highway"] = places["street_key"].isin({h.replace(" ", "") for h in highways})

    con.register("ticket_rows", tickets)
    con.register("camera_locations", places)
    run_sql(con, "02_camera_activity.sql")
    activity = con.execute("SELECT * FROM camera_activity ORDER BY site_id, month").df()
    return con, crashes, places, activity, segments, corners


def unplaced_corridors(places):
    """Streets with a fixed camera whose exact corner couldn't be found."""
    lost = places[(places["match"] != "mobile") & places["x"].isna()]
    return set(lost["corridor"])


def street_cameras(activity):
    """Leave out cameras filed under a highway, usually on its service road.

    Crashes there can't be told apart from crashes on the highway itself.
    """
    return activity[~activity["on_highway"]]


def label(crashes, places, sites, start, end, **distances):
    """Crashes on regular streets between two dates, labelled by stretch."""
    window = crashes[~crashes["on_highway"]
                     & (crashes["crash_date"] >= start) & (crashes["crash_date"] < end)]
    return design.label_stretches(window, sites, unplaced_corridors(places), **distances)


def save_table(table, name):
    table.to_csv(RESULTS / f"{name}.csv", index=False, float_format="%.6g")


def save_json(values, name):
    """Write results as JSON, rounded to six significant digits."""
    def clean(value):
        if isinstance(value, dict):
            return {str(key): clean(item) for key, item in value.items()}
        if isinstance(value, (str, int)):
            return value
        return float(f"{value:.6g}")

    (RESULTS / f"{name}.json").write_text(json.dumps(clean(values), indent=2) + "\n")
