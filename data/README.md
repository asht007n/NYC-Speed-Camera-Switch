# Data

Everything comes from [NYC Open Data](https://opendata.cityofnewyork.us/) through its public API.
No account or key is needed. The files are downloaded by `cameras/download.py` and are not stored
in this repository.

| File | Source | Rows | What is used |
|---|---|---|---|
| `nyc_crashes.csv.gz` | [Motor Vehicle Collisions - Crashes](https://data.cityofnewyork.us/d/h9gi-nx95) | 583,049 | Police-reported crashes, August 2020 to July 2026 |
| `nyc_camera_tickets.csv.gz` | Parking Violations Issued, fiscal years [2021](https://data.cityofnewyork.us/d/kvfd-bves), [2022](https://data.cityofnewyork.us/d/7mxj-7a6y), [2023](https://data.cityofnewyork.us/d/869v-vr48), [2024](https://data.cityofnewyork.us/d/8zf9-spf8), [2025](https://data.cityofnewyork.us/d/m5vz-tzqv), [2026](https://data.cityofnewyork.us/d/9mwx-gamw) | 153,409 | Speed camera tickets (code 36), counted by location and month |
| `nyc_centerline.csv.gz` | [Centerline](https://data.cityofnewyork.us/d/inkn-q76z) | 122,360 | Street names, shapes, lanes, widths and speed limits |
| `nyc_schools.csv.gz` | [Facilities Database](https://data.cityofnewyork.us/d/ji82-xba5) | 3,005 | K-12 school locations |

The results in this repository use data downloaded on December 16, 2026. The city corrects old crash
records from time to time, so a later download can shift the numbers slightly.

## Things to know

- **The city doesn't publish a list of camera locations.** They are rebuilt from tickets, which give a
  street and cross street such as `SB ROCKAWAY PKWY @ AVE J`. The text is cut after 20 characters and
  continued in a second column, and spelling varies (`UNION TRPK`, `MAINST`).
- **Matching:** 98% of the 2,946 fixed-camera locations, with 97% of the tickets, were placed on the map.
  Streets with a camera that couldn't be placed are left out of the comparison.
- **Mobile units** are written as a block ("EB HILLSIDE AV. 235 CT - 242 ST"). They issued 0.4% of tickets
  and are not used.
- **Overlap:** the fiscal 2023 file repeats tickets from July to September 2023 that are also in the fiscal
  2024 file. The repeats are skipped.
- **Crash locations:** 93% of crashes have usable coordinates. The rest are dropped.
- **Highways** are left out, because school-zone cameras aren't placed on limited-access roads. They hold 10% of the located crashes.
