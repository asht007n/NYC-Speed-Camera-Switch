"""Check the raw data: camera matching, the August 2022 switch, crash coverage."""

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cameras import download, pipeline


def main():
    download.download_all()
    con, crashes, places, activity, _, _ = pipeline.build()
    pipeline.RESULTS.mkdir(exist_ok=True)

    matching = places.groupby("match").agg(
        locations=("location", "size"), tickets=("tickets", "sum"))
    fixed = places[places["match"] != "mobile"]
    placed = fixed[fixed["x"].notna()]

    switch = pipeline.run_sql(con, "03_switch_check.sql").df()
    raw = con.execute("SELECT count(*) FROM raw_crashes").fetchone()[0]
    facts = {
        "crashes_downloaded": raw,
        "crashes_with_coordinates": len(crashes),
        "share_with_coordinates": len(crashes) / raw,
        "injury_crashes_with_coordinates": int(crashes["has_injury"].sum()),
        "share_on_highways": crashes["on_highway"].mean(),
        "tickets": int(places["tickets"].sum()),
        "fixed_camera_locations": len(fixed),
        "share_of_locations_placed": len(placed) / len(fixed),
        "share_of_fixed_tickets_placed": placed["tickets"].sum() / fixed["tickets"].sum(),
        "camera_sites": activity["site_id"].nunique(),
    }
    pipeline.save_table(matching.reset_index(), "camera_matching")
    pipeline.save_table(switch, "switch_check")
    pipeline.save_json(facts, "data_facts")
    print(matching, "\n", pd.Series(facts).to_string())


if __name__ == "__main__":
    main()
