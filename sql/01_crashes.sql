-- One row per crash, with the hours that matter for the design.
-- Cameras used to run on weekdays from 6 a.m. to 10 p.m. Those are the "old"
-- hours. Nights and weekends were added on August 1, 2022: the "new" hours.
CREATE OR REPLACE TABLE crashes AS
WITH typed AS (
    SELECT
        collision_id,
        CAST(crash_date AS DATE)                            AS crash_date,
        CAST(split_part(crash_time, ':', 1) AS INTEGER)     AS hour,
        -- a zero coordinate means the location was never filled in
        nullif(CAST(latitude AS DOUBLE), 0)                 AS latitude,
        nullif(CAST(longitude AS DOUBLE), 0)                AS longitude,
        on_street_name,
        cross_street_name,
        off_street_name,
        coalesce(CAST(number_of_persons_injured AS INTEGER), 0) AS injured,
        coalesce(CAST(number_of_persons_killed AS INTEGER), 0)  AS killed
    FROM raw_crashes
)
SELECT
    *,
    date_trunc('month', crash_date)                         AS month,
    isodow(crash_date) >= 6                                 AS is_weekend,
    isodow(crash_date) >= 6 OR hour >= 22 OR hour < 6       AS new_hours,
    injured + killed > 0                                    AS has_injury
FROM typed
WHERE latitude IS NOT NULL AND longitude IS NOT NULL;
