"""The SQL on hand-made rows, and the downloader against a stand-in for the portal."""

import csv
import gzip
import io

import duckdb
import pandas as pd
import pytest

from cameras import download, pipeline


def test_crash_hours_and_injuries():
    con = duckdb.connect()
    rows = [  # 2022-08-05 is a Friday
        ("a", "2022-08-05T00:00:00.000", "05:59", "40.7", "-73.9", "0", "0"),
        ("b", "2022-08-05T00:00:00.000", "06:00", "40.7", "-73.9", "1", "0"),
        ("c", "2022-08-05T00:00:00.000", "21:59", "40.7", "-73.9", "0", "1"),
        ("d", "2022-08-05T00:00:00.000", "22:00", "40.7", "-73.9", None, "0"),
        ("e", "2022-08-06T00:00:00.000", "12:00", "40.7", "-73.9", "0", "0"),
        ("f", "2022-08-05T00:00:00.000", "12:00", "0", "0", "2", "0"),
    ]
    raw = pd.DataFrame(rows, columns=[
        "collision_id", "crash_date", "crash_time", "latitude", "longitude",
        "number_of_persons_injured", "number_of_persons_killed"])
    raw["on_street_name"] = raw["cross_street_name"] = raw["off_street_name"] = "X"
    con.register("raw_crashes", raw)
    pipeline.run_sql(con, "01_crashes.sql")
    crashes = con.execute("SELECT * FROM crashes ORDER BY collision_id").df()
    assert crashes["collision_id"].tolist() == list("abcde")  # f has no real location
    assert crashes["new_hours"].tolist() == [True, False, False, True, True]
    assert crashes["has_injury"].tolist() == [False, True, True, False, False]


def test_camera_activity_merges_both_directions():
    con = duckdb.connect()
    con.register("ticket_rows", pd.DataFrame({
        "location": ["NB A @ B", "SB A @ B", "NB LOST"], "violation_county": "QN",
        "month": "2022-08-01T00:00:00.000", "tickets": ["3", "4", "9"],
        "new_hours_tickets": ["1", "0", "0"]}))
    con.register("camera_locations", pd.DataFrame({
        "location": ["NB A @ B", "SB A @ B", "NB LOST"], "violation_county": "QN",
        "corridor": "QN|A", "on_highway": False, "x": [10.2, 10.4, None], "y": [5.0, 5.0, None]}))
    pipeline.run_sql(con, "02_camera_activity.sql")
    activity = con.execute("SELECT * FROM camera_activity").df()
    assert len(activity) == 1
    assert activity.loc[0, ["tickets", "new_hours_tickets"]].tolist() == [7, 1]


class FakePortal:
    """Serves `total` rows in pages and fails the first request."""

    def __init__(self, total):
        self.total, self.calls = total, 0

    def __call__(self, url, params, timeout):
        self.calls += 1
        reply = type("Reply", (), {"status_code": 200, "raise_for_status": lambda self: None})()
        if self.calls == 1:
            reply.status_code = 503
            return reply
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["id"])
        stop = min(params["$offset"] + params["$limit"], self.total)
        writer.writerows([i] for i in range(params["$offset"], stop))
        reply.text = buffer.getvalue()
        return reply


def test_download_pages_retries_and_keeps_every_row(tmp_path, monkeypatch):
    monkeypatch.setattr(download.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(download, "PAGE", 100)
    monkeypatch.setitem(download.EXTRACTS, "demo", [("abcd-1234", {"$order": "id"})])
    path = download.download("demo", tmp_path, get=FakePortal(250))
    with gzip.open(path, "rt") as file:
        ids = [int(row["id"]) for row in csv.DictReader(file)]
    assert ids == list(range(250))


def test_download_gives_up_on_a_dead_portal(monkeypatch):
    monkeypatch.setattr(download.time, "sleep", lambda seconds: None)
    broken = type("Reply", (), {"status_code": 500})()
    with pytest.raises(RuntimeError, match="after 6 tries"):
        download.request("http://x", {}, get=lambda *args, **kwargs: broken)


def test_ticket_queries_cover_each_fiscal_year_once():
    queries = download.ticket_queries()
    assert len(queries) == 6 * 13
    assert "issue_date >= '2020-06-01' and issue_date < '2020-07-01'" in queries[0][1]["$where"]
    assert "issue_date >= '2026-06-01' and issue_date < '2026-07-01'" in queries[-1][1]["$where"]
