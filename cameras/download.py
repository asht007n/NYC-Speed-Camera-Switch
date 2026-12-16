"""Download the four public extracts from NYC Open Data.

Each extract is one or more queries to the Socrata API. Results come back in
pages, sorted so that no row is skipped or repeated between pages.
"""

import csv
import gzip
import io
import time
from datetime import date
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
PORTAL = "https://data.cityofnewyork.us/resource"
PAGE = 50_000

# Parking and camera violations are published as one dataset per fiscal year
TICKET_DATASETS = {
    2021: "kvfd-bves",
    2022: "7mxj-7a6y",
    2023: "869v-vr48",
    2024: "8zf9-spf8",
    2025: "m5vz-tzqv",
    2026: "9mwx-gamw",
}

# Cameras used to run on weekdays from 6 a.m. to 10 p.m. Every other hour is
# "new". Ticket times look like 0726P, and 12 a.m. is written as 12xxA.
NEW_HOURS = "date_extract_dow(issue_date) in (0,6) or " + " or ".join(
    f"violation_time like '{hour}%{half}'"
    for hour, half in [("10", "P"), ("11", "P"), ("12", "A"), ("01", "A"),
                       ("02", "A"), ("03", "A"), ("04", "A"), ("05", "A")]
)

CRASHES = {
    "$select": "collision_id,crash_date,crash_time,borough,latitude,longitude,"
               "on_street_name,cross_street_name,off_street_name,"
               "number_of_persons_injured,number_of_persons_killed",
    "$where": "crash_date >= '2020-08-01' and crash_date < '2026-08-01'",
    "$order": "collision_id",
}
TICKETS = {
    "$select": "street_name,intersecting_street,violation_county,"
               "date_trunc_ym(issue_date) as month,count(*) as tickets,"
               f"sum(case({NEW_HOURS},1,true,0)) as new_hours_tickets",
    "$group": "street_name,intersecting_street,violation_county,month",
    "$order": "street_name,intersecting_street,violation_county",
}
CENTERLINE = {
    "$select": "physicalid,rw_type,status,boroughcode,full_street_name,posted_speed,"
               "number_travel_lanes,streetwidth,segmentlength,trafdir,the_geom",
    "$order": "physicalid",
}
SCHOOLS = {
    "$select": "uid,facname,facsubgrp,boro,latitude,longitude",
    "$where": "facgroup = 'SCHOOLS (K-12)' and "
              "facsubgrp <> 'GED AND ALTERNATIVE HIGH SCHOOL EQUIVALENCY'",
    "$order": "uid",
}


def ticket_queries():
    """Ticket counts by location, one query per month.

    Asking for a whole year at once times out on the portal. Each fiscal year runs
    from July to June, and its file also holds some tickets from the June before.
    The fiscal 2023 file repeats July to September 2023, so later months are left out.
    """
    queries = []
    for year, dataset in TICKET_DATASETS.items():
        for step in range(13):
            first = add_months(date(year - 1, 6, 1), step)
            where = (f"violation_code = 36 and issue_date >= '{first}' "
                     f"and issue_date < '{add_months(first, 1)}'")
            queries.append((dataset, {**TICKETS, "$where": where}))
    return queries


def add_months(day, months):
    total = day.year * 12 + day.month - 1 + months
    return date(total // 12, total % 12 + 1, 1)


EXTRACTS = {
    "nyc_crashes": [("h9gi-nx95", CRASHES)],
    "nyc_camera_tickets": ticket_queries(),
    "nyc_centerline": [("inkn-q76z", CENTERLINE)],
    "nyc_schools": [("ji82-xba5", SCHOOLS)],
}


def request(url, params, get, tries=6, wait=10):
    """Get one page, retrying when the portal is slow or returns a server error."""
    for attempt in range(1, tries + 1):
        try:
            response = get(url, params=params, timeout=300)
            if response.status_code < 500:
                response.raise_for_status()
                return response.text
            problem = f"server error {response.status_code}"
        except (requests.Timeout, requests.ConnectionError) as error:
            problem = type(error).__name__
        if attempt < tries:
            time.sleep(wait * attempt)
    raise RuntimeError(f"Gave up on {url} after {tries} tries: {problem}")


def fetch_pages(dataset, query, get=requests.get, page=PAGE):
    """Yield lists of rows (as dictionaries) until a short page arrives."""
    offset = 0
    while True:
        params = {**query, "$limit": page, "$offset": offset}
        text = request(f"{PORTAL}/{dataset}.csv", params, get)
        rows = list(csv.DictReader(io.StringIO(text)))
        yield rows
        if len(rows) < page:
            return
        offset += page


def download(name, folder=DATA, get=requests.get):
    """Save one extract as a compressed CSV, unless it is already there."""
    path = Path(folder) / f"{name}.csv.gz"
    if path.exists():
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    # Write to a temporary name first, so a broken download is never mistaken for data
    partial = path.with_suffix(".partial")
    writer = None
    with gzip.open(partial, "wt", newline="", encoding="utf-8") as file:
        for dataset, query in EXTRACTS[name]:
            for rows in fetch_pages(dataset, query, get):
                if not rows:
                    continue
                if writer is None:
                    writer = csv.DictWriter(file, fieldnames=list(rows[0]))
                    writer.writeheader()
                writer.writerows(rows)
    partial.replace(path)
    return path


def download_all():
    for name in EXTRACTS:
        print("ready:", download(name).name)
