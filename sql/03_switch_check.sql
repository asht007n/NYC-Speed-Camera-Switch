-- Did cameras really start ticketing at night and on weekends in August 2022?
SELECT
    CAST(month AS DATE)                                         AS month,
    sum(CAST(tickets AS INTEGER))                               AS tickets,
    sum(CAST(new_hours_tickets AS INTEGER))                     AS new_hours_tickets,
    sum(CAST(new_hours_tickets AS INTEGER)) * 1.0
        / sum(CAST(tickets AS INTEGER))                         AS new_hours_share,
    sum(CAST(tickets AS INTEGER))
        - lag(sum(CAST(tickets AS INTEGER))) OVER (ORDER BY CAST(month AS DATE)) AS change_from_last_month
FROM raw_tickets
GROUP BY CAST(month AS DATE)
ORDER BY month;
