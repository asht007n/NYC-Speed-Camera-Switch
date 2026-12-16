-- Tickets per camera site and month, after joining ticket locations to map points.
-- Cameras facing both directions at one corner of one street are a single site.
CREATE OR REPLACE TABLE camera_activity AS
WITH tickets AS (
    SELECT
        l.corridor,
        l.on_highway,
        round(l.x) AS x,
        round(l.y) AS y,
        CAST(t.month AS DATE)              AS month,
        CAST(t.tickets AS INTEGER)         AS tickets,
        CAST(t.new_hours_tickets AS INTEGER) AS new_hours_tickets
    FROM ticket_rows t
    JOIN camera_locations l USING (location, violation_county)
    WHERE l.x IS NOT NULL
)
SELECT
    dense_rank() OVER (ORDER BY corridor, x, y) AS site_id,
    corridor, on_highway, x, y, month,
    sum(tickets)            AS tickets,
    sum(new_hours_tickets)  AS new_hours_tickets
FROM tickets
GROUP BY corridor, on_highway, x, y, month
ORDER BY site_id, month;
