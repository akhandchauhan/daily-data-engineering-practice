-- Reference queries written by the importer. Block header: "-- @<problem number> <why>".
-- @534 the SQL in the file has a syntax error
SELECT player_id, event_date,
       SUM(games_played) OVER (PARTITION BY player_id ORDER BY event_date) AS games_played_so_far
FROM Activity;

-- @571 the file's query names the column num and depends on expanding every number
WITH t AS (
    SELECT num, frequency,
           SUM(frequency) OVER (ORDER BY num) AS upto,
           SUM(frequency) OVER () AS total
    FROM Numbers
)
SELECT ROUND(AVG(num), 1) AS median
FROM t
WHERE frequency > 0
  AND upto >= total / 2
  AND upto - frequency <= total / 2;

-- @580 the file's m1 merges departments that share a name
SELECT d.dept_name, COUNT(s.student_id) AS student_number
FROM Department d
LEFT JOIN Student s ON s.dept_id = d.dept_id
GROUP BY d.dept_id, d.dept_name
ORDER BY student_number DESC, d.dept_name;

-- @1098 the file's methods do not bound the last year or the one-month limit exactly
SELECT b.book_id, b.name
FROM Books b
LEFT JOIN Orders o
  ON o.book_id = b.book_id
 AND o.dispatch_date BETWEEN '2018-06-23' AND '2019-06-23'
WHERE b.available_from <= '2019-05-23'
GROUP BY b.book_id, b.name
HAVING COALESCE(SUM(o.quantity), 0) < 10;

-- @1107 the file's methods name the column activity_date instead of login_date
SELECT login_date, COUNT(*) AS user_count
FROM (
    SELECT user_id, MIN(activity_date) AS login_date
    FROM Traffic
    WHERE activity = 'login'
    GROUP BY user_id
) f
WHERE DATEDIFF('2019-06-30', login_date) BETWEEN 0 AND 90
GROUP BY login_date;

-- @1149 the file's m1 has no ORDER BY, which the statement requires
SELECT DISTINCT viewer_id AS id
FROM Views
GROUP BY viewer_id, view_date
HAVING COUNT(DISTINCT article_id) > 1
ORDER BY id;

-- @1194 the file's m1 drops players without a match, who have 0 points
WITH scores AS (
    SELECT first_player AS player_id, first_score AS score FROM Matches
    UNION ALL
    SELECT second_player, second_score FROM Matches
),
ranked AS (
    SELECT p.group_id, p.player_id,
           ROW_NUMBER() OVER (PARTITION BY p.group_id
                              ORDER BY COALESCE(SUM(s.score), 0) DESC, p.player_id) AS rn
    FROM Players p
    LEFT JOIN scores s ON s.player_id = p.player_id
    GROUP BY p.group_id, p.player_id
)
SELECT group_id, player_id
FROM ranked
WHERE rn = 1;

-- @1205 no unflagged method was checked for months with only declined transactions
SELECT month, country,
       SUM(kind = 'approved') AS approved_count,
       SUM(IF(kind = 'approved', amount, 0)) AS approved_amount,
       SUM(kind = 'chargeback') AS chargeback_count,
       SUM(IF(kind = 'chargeback', amount, 0)) AS chargeback_amount
FROM (
    SELECT DATE_FORMAT(trans_date, '%Y-%m') AS month, country, 'approved' AS kind, amount
    FROM Transactions
    WHERE state = 'approved'
    UNION ALL
    SELECT DATE_FORMAT(c.trans_date, '%Y-%m'), t.country, 'chargeback', t.amount
    FROM Chargebacks c
    JOIN Transactions t ON t.id = c.trans_id
) x
GROUP BY month, country;

-- @1285 ROW_NUMBER() is unsigned, so the file's m1 errors for log_id below 1
SELECT MIN(log_id) AS start_id, MAX(log_id) AS end_id
FROM (
    SELECT log_id, log_id - CAST(ROW_NUMBER() OVER (ORDER BY log_id) AS SIGNED) AS grp
    FROM Logs
) t
GROUP BY grp
ORDER BY start_id;

-- @1294 the file's m1 merges countries that share a name
SELECT c.country_name,
       CASE WHEN AVG(w.weather_state) <= 15 THEN 'Cold'
            WHEN AVG(w.weather_state) >= 25 THEN 'Hot'
            ELSE 'Warm' END AS weather_type
FROM Countries c
JOIN Weather w ON w.country_id = c.country_id
WHERE w.day BETWEEN '2019-11-01' AND '2019-11-30'
GROUP BY c.country_id, c.country_name;

-- @1336 the file's query names the column visit_count instead of visits_count
WITH RECURSIVE per_visit AS (
    SELECT v.user_id, v.visit_date, COUNT(t.user_id) AS cnt
    FROM Visits v
    LEFT JOIN Transactions t ON t.user_id = v.user_id AND t.transaction_date = v.visit_date
    GROUP BY v.user_id, v.visit_date
),
nums AS (
    SELECT 0 AS n, (SELECT MAX(cnt) FROM per_visit) AS top
    UNION ALL
    SELECT n + 1, top FROM nums WHERE n < top
)
SELECT nums.n AS transactions_count, COUNT(p.user_id) AS visits_count
FROM nums
LEFT JOIN per_visit p ON p.cnt = nums.n
GROUP BY nums.n
ORDER BY transactions_count;

-- @1369 the table may hold duplicate rows; the file's m1 then loses users with one (repeated) activity
WITH ranked AS (
    SELECT username, activity, startDate, endDate,
           DENSE_RANK() OVER (PARTITION BY username ORDER BY startDate DESC) AS rn,
           COUNT(*) OVER (PARTITION BY username) AS cnt
    FROM (SELECT DISTINCT username, activity, startDate, endDate FROM UserActivity) u
)
SELECT username, activity, startDate, endDate
FROM ranked
WHERE rn = 2 OR cnt = 1;

-- @1384 the file's methods return a NULL year for a product without sales, or need more than the sample to be right
WITH RECURSIVE years AS (
    SELECT product_id, period_start, period_end, average_daily_sales, YEAR(period_start) AS y
    FROM Sales
    UNION ALL
    SELECT product_id, period_start, period_end, average_daily_sales, y + 1
    FROM years
    WHERE y < YEAR(period_end)
)
SELECT p.product_id, p.product_name, y.y AS report_year,
       SUM((DATEDIFF(LEAST(y.period_end, MAKEDATE(y.y + 1, 1) - INTERVAL 1 DAY),
                     GREATEST(y.period_start, MAKEDATE(y.y, 1))) + 1) * y.average_daily_sales) AS total_amount
FROM years y
JOIN Product p ON p.product_id = y.product_id
GROUP BY p.product_id, p.product_name, y.y
ORDER BY p.product_id, report_year;

-- @1445 the file's m1 returns NULL or no row when one fruit is missing on a day
SELECT sale_date,
       SUM(CASE fruit WHEN 'apples' THEN sold_num WHEN 'oranges' THEN -sold_num END) AS diff
FROM Sales
GROUP BY sale_date
ORDER BY sale_date;

-- @1454 the file's methods have no ORDER BY, which the statement requires
WITH days AS (
    SELECT DISTINCT id, login_date FROM Logins
),
grp AS (
    SELECT id, DATE_SUB(login_date, INTERVAL ROW_NUMBER() OVER (PARTITION BY id ORDER BY login_date) DAY) AS g
    FROM days
)
SELECT DISTINCT a.id, a.name
FROM grp
JOIN Accounts a ON a.id = grp.id
GROUP BY a.id, a.name, grp.g
HAVING COUNT(*) >= 5
ORDER BY a.id;

-- @1468 the file's m1 rounds up (CEIL) instead of to the nearest integer
SELECT company_id, employee_id, employee_name,
       ROUND(salary * CASE WHEN top < 1000 THEN 1
                           WHEN top <= 10000 THEN 0.76
                           ELSE 0.51 END) AS salary
FROM (
    SELECT s.*, MAX(salary) OVER (PARTITION BY company_id) AS top
    FROM Salaries s
) t;

-- @1501 the file's query compares with twice the global average
SELECT c.name AS country
FROM Country c
JOIN Person p ON LEFT(p.phone_number, 3) = c.country_code
JOIN Calls ca ON p.id IN (ca.caller_id, ca.callee_id)
GROUP BY c.country_code, c.name
HAVING AVG(ca.duration) > (SELECT AVG(duration) FROM Calls);

-- @1613 the file's methods return 1 for an empty table
WITH RECURSIVE nums AS (
    SELECT 1 AS ids
    UNION ALL
    SELECT ids + 1 FROM nums WHERE ids < (SELECT MAX(customer_id) FROM Customers)
)
SELECT ids
FROM nums
WHERE ids <= (SELECT MAX(customer_id) FROM Customers)
  AND ids NOT IN (SELECT customer_id FROM Customers)
ORDER BY ids;

-- @1635 the file's query drops months in which no driver has joined yet
WITH RECURSIVE months AS (
    SELECT 1 AS month
    UNION ALL
    SELECT month + 1 FROM months WHERE month < 12
)
SELECT m.month,
       (SELECT COUNT(*) FROM Drivers d
        WHERE d.join_date < MAKEDATE(2020, 1) + INTERVAL m.month MONTH) AS active_drivers,
       (SELECT COUNT(*) FROM AcceptedRides a JOIN Rides r ON r.ride_id = a.ride_id
        WHERE YEAR(r.requested_at) = 2020 AND MONTH(r.requested_at) = m.month) AS accepted_rides
FROM months m
ORDER BY m.month;

-- @1645 the file's m1 has no ORDER BY, which the statement requires
WITH RECURSIVE months AS (
    SELECT 1 AS month
    UNION ALL
    SELECT month + 1 FROM months WHERE month < 12
),
stats AS (
    SELECT m.month,
           (SELECT COUNT(*) FROM Drivers d
            WHERE d.join_date < MAKEDATE(2020, 1) + INTERVAL m.month MONTH) AS available,
           (SELECT COUNT(DISTINCT a.driver_id) FROM AcceptedRides a JOIN Rides r ON r.ride_id = a.ride_id
            WHERE YEAR(r.requested_at) = 2020 AND MONTH(r.requested_at) = m.month) AS working
    FROM months m
)
SELECT month, COALESCE(ROUND(100 * working / NULLIF(available, 0), 2), 0) AS working_percentage
FROM stats
ORDER BY month;

-- @1809 the file's m1 leaves out sessions of customers who saw no ads at all
SELECT p.session_id
FROM Playback p
WHERE NOT EXISTS (
    SELECT 1
    FROM Ads a
    WHERE a.customer_id = p.customer_id
      AND a.timestamp BETWEEN p.start_time AND p.end_time
);

-- @1811 ROW_NUMBER() is unsigned, so the file's m1 errors for contest_id below 1
WITH medals AS (
    SELECT gold_medal AS user_id, contest_id FROM Contests
    UNION
    SELECT silver_medal, contest_id FROM Contests
    UNION
    SELECT bronze_medal, contest_id FROM Contests
),
grp AS (
    SELECT user_id, contest_id - CAST(ROW_NUMBER() OVER (PARTITION BY user_id ORDER BY contest_id) AS SIGNED) AS g
    FROM medals
),
picked AS (
    SELECT user_id FROM grp GROUP BY user_id, g HAVING COUNT(*) >= 3
    UNION
    SELECT gold_medal FROM Contests GROUP BY gold_medal HAVING COUNT(*) >= 3
)
SELECT u.name, u.mail
FROM picked
JOIN Users u ON u.user_id = picked.user_id;

-- @1841 the file's query names the columns goals_for/goals_against instead of goal_for/goal_against
WITH sides AS (
    SELECT home_team_id AS team_id, home_team_goals AS gf, away_team_goals AS ga FROM Matches
    UNION ALL
    SELECT away_team_id, away_team_goals, home_team_goals FROM Matches
)
SELECT t.team_name,
       COUNT(s.team_id) AS matches_played,
       COALESCE(SUM(CASE WHEN gf > ga THEN 3 WHEN gf = ga THEN 1 ELSE 0 END), 0) AS points,
       COALESCE(SUM(gf), 0) AS goal_for,
       COALESCE(SUM(ga), 0) AS goal_against,
       COALESCE(SUM(gf - ga), 0) AS goal_diff
FROM Teams t
JOIN sides s ON s.team_id = t.team_id
GROUP BY t.team_id, t.team_name
ORDER BY points DESC, goal_diff DESC, t.team_name;

-- @1990 the file's first method only knows platforms and experiments that occur in the data
SELECT p.platform, e.experiment_name, COUNT(x.experiment_id) AS num_experiments
FROM (SELECT 'Android' AS platform UNION ALL SELECT 'IOS' UNION ALL SELECT 'Web') p
CROSS JOIN (SELECT 'Reading' AS experiment_name UNION ALL SELECT 'Sports' UNION ALL SELECT 'Programming') e
LEFT JOIN Experiments x ON x.platform = p.platform AND x.experiment_name = e.experiment_name
GROUP BY p.platform, e.experiment_name;

-- @2004 the file's methods add candidates with equal salaries as one block
WITH cum AS (
    SELECT experience, SUM(salary) OVER (PARTITION BY experience ORDER BY salary, employee_id) AS total
    FROM Candidates
),
senior AS (
    SELECT COUNT(*) AS cnt, COALESCE(MAX(total), 0) AS spent
    FROM cum
    WHERE experience = 'Senior' AND total <= 70000
)
SELECT 'Senior' AS experience, cnt AS accepted_candidates
FROM senior
UNION ALL
SELECT 'Junior', COUNT(*)
FROM cum
WHERE experience = 'Junior' AND total <= 70000 - (SELECT spent FROM senior);

-- @2020 the file's m2 misses a subscription that starts before and ends after 2021
SELECT COUNT(DISTINCT s.account_id) AS accounts_count
FROM Subscriptions s
WHERE s.start_date <= '2021-12-31'
  AND s.end_date >= '2021-01-01'
  AND NOT EXISTS (
      SELECT 1 FROM Streams st
      WHERE st.account_id = s.account_id AND YEAR(st.stream_date) = 2021
  );

-- @2142 the file's m1 misses a passenger who arrives at time 0
WITH b AS (
    SELECT bus_id, arrival_time, LAG(arrival_time) OVER (ORDER BY arrival_time) AS prev_time
    FROM Buses
)
SELECT b.bus_id, COUNT(p.passenger_id) AS passengers_cnt
FROM b
LEFT JOIN Passengers p
  ON p.arrival_time <= b.arrival_time
 AND (b.prev_time IS NULL OR p.arrival_time > b.prev_time)
GROUP BY b.bus_id
ORDER BY b.bus_id;

-- @2153 the file's query does not carry waiting passengers over several buses
WITH RECURSIVE b AS (
    SELECT bus_id, capacity,
           ROW_NUMBER() OVER (ORDER BY arrival_time) AS rn,
           (SELECT COUNT(*) FROM Passengers p WHERE p.arrival_time <= Buses.arrival_time) AS arrived
    FROM Buses
),
run AS (
    SELECT rn, bus_id, CAST(LEAST(capacity, arrived) AS SIGNED) AS boarded,
           CAST(LEAST(capacity, arrived) AS SIGNED) AS total
    FROM b
    WHERE rn = 1
    UNION ALL
    SELECT b.rn, b.bus_id, LEAST(b.capacity, b.arrived - run.total),
           run.total + LEAST(b.capacity, b.arrived - run.total)
    FROM run
    JOIN b ON b.rn = run.rn + 1
)
SELECT bus_id, boarded AS passengers_cnt
FROM run
ORDER BY bus_id;

-- @2394 the file's m1 rounds the minutes of a session down instead of up
SELECT e.employee_id
FROM Employees e
LEFT JOIN Logs l ON l.employee_id = e.employee_id
GROUP BY e.employee_id, e.needed_hours
HAVING COALESCE(SUM(CEIL(TIMESTAMPDIFF(SECOND, l.in_time, l.out_time) / 60)), 0) < e.needed_hours * 60;

-- @2494 the file's query returns an extra column and only compares neighbouring rows
WITH m AS (
    SELECT hall_id, start_date, end_date,
           MAX(end_date) OVER (PARTITION BY hall_id ORDER BY start_date, end_date
                              ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) AS prev_end
    FROM hall_events
),
g AS (
    SELECT m.*, SUM(prev_end IS NULL OR start_date > prev_end)
                OVER (PARTITION BY hall_id ORDER BY start_date, end_date
                      ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS grp
    FROM m
)
SELECT hall_id, MIN(start_date) AS start_date, MAX(end_date) AS end_date
FROM g
GROUP BY hall_id, grp;

-- @2701 the file's m2 leaves the order of several periods of one customer open
WITH t AS (
    SELECT customer_id, transaction_date,
           CASE WHEN DATEDIFF(transaction_date, LAG(transaction_date) OVER w) = 1
                 AND amount > LAG(amount) OVER w THEN 0 ELSE 1 END AS new_run
    FROM Transactions
    WINDOW w AS (PARTITION BY customer_id ORDER BY transaction_date)
),
g AS (
    SELECT t.*, SUM(new_run) OVER (PARTITION BY customer_id ORDER BY transaction_date) AS grp
    FROM t
)
SELECT customer_id, MIN(transaction_date) AS consecutive_start, MAX(transaction_date) AS consecutive_end
FROM g
GROUP BY customer_id, grp
HAVING COUNT(*) >= 3
ORDER BY customer_id, consecutive_start;

-- @2783 the file's m1 counts a booking for a flight without passengers
SELECT f.flight_id,
       LEAST(f.capacity, COUNT(p.passenger_id)) AS booked_cnt,
       GREATEST(CAST(COUNT(p.passenger_id) AS SIGNED) - f.capacity, 0) AS waitlist_cnt
FROM Flights f
LEFT JOIN Passengers p ON p.flight_id = f.flight_id
GROUP BY f.flight_id, f.capacity
ORDER BY f.flight_id;

-- @2793 the file's methods with a LEFT JOIN from Flights return a NULL passenger for an empty flight
SELECT passenger_id, IF(rn <= capacity, 'Confirmed', 'Waitlist') AS Status
FROM (
    SELECT p.passenger_id, f.capacity,
           ROW_NUMBER() OVER (PARTITION BY p.flight_id ORDER BY p.booking_time) AS rn
    FROM Passengers p
    JOIN Flights f ON f.flight_id = p.flight_id
) t
ORDER BY passenger_id;

-- @2820 1.0 / COUNT(*) is cut to 5 decimals, so three votes of 1/3 do not tie with one full vote
WITH shares AS (
    SELECT candidate, 1e0 / COUNT(*) OVER (PARTITION BY voter) AS share
    FROM Votes
    WHERE candidate IS NOT NULL
),
totals AS (
    SELECT candidate, RANK() OVER (ORDER BY ROUND(SUM(share), 6) DESC) AS rk
    FROM shares
    GROUP BY candidate
)
SELECT candidate
FROM totals
WHERE rk = 1
ORDER BY candidate;

-- @2837 the SQL in the file has a syntax error
SELECT u.user_id, u.name, COALESCE(SUM(r.distance), 0) AS `traveled distance`
FROM Users u
LEFT JOIN Rides r ON r.user_id = u.user_id
GROUP BY u.user_id, u.name
ORDER BY u.user_id;

-- @2991 the file's methods write "No Second winery"/"No Second Winery"; the example shows "No second winery"
WITH ranked AS (
    SELECT country, CONCAT(winery, ' (', SUM(points), ')') AS label,
           ROW_NUMBER() OVER (PARTITION BY country ORDER BY SUM(points) DESC, winery) AS rn
    FROM Wineries
    GROUP BY country, winery
)
SELECT country,
       MAX(IF(rn = 1, label, NULL)) AS top_winery,
       COALESCE(MAX(IF(rn = 2, label, NULL)), 'No second winery') AS second_winery,
       COALESCE(MAX(IF(rn = 3, label, NULL)), 'No third winery') AS third_winery
FROM ranked
GROUP BY country
ORDER BY country;

-- @3052 the file's query returns NULL or no row when one item type is missing
WITH t AS (
    SELECT COALESCE(SUM(IF(item_type = 'prime_eligible', square_footage, 0)), 0) AS p_area,
           COALESCE(SUM(item_type = 'prime_eligible'), 0) AS p_num,
           COALESCE(SUM(IF(item_type = 'not_prime', square_footage, 0)), 0) AS n_area,
           COALESCE(SUM(item_type = 'not_prime'), 0) AS n_num
    FROM Inventory
),
p AS (
    SELECT t.*, COALESCE(FLOOR(500000 / NULLIF(p_area, 0)), 0) AS p_sets FROM t
)
SELECT 'prime_eligible' AS item_type, p_sets * p_num AS item_count
FROM p
UNION ALL
SELECT 'not_prime', COALESCE(FLOOR((500000 - p_sets * p_area) / NULLIF(n_area, 0)), 0) * n_num
FROM p
ORDER BY item_count DESC, item_type DESC;

-- @3055 the file's m1 has an extra column; m2 cuts ties at the 5 percent limit by policy_id
SELECT policy_id, state, fraud_score
FROM (
    SELECT f.*, PERCENT_RANK() OVER (PARTITION BY state ORDER BY fraud_score DESC) AS pr
    FROM Fraud f
) t
WHERE pr <= 0.05
ORDER BY state, fraud_score DESC, policy_id;

-- @3056 the file's m1 returns NULL percentages for an age group without activities
SELECT g.age_bucket,
       ROUND(100 * SUM(IF(a.activity_type = 'send', a.time_spent, 0)) / SUM(a.time_spent), 2) AS send_perc,
       ROUND(100 * SUM(IF(a.activity_type = 'open', a.time_spent, 0)) / SUM(a.time_spent), 2) AS open_perc
FROM Activities a
JOIN Age g ON g.user_id = a.user_id
GROUP BY g.age_bucket;

-- @3059 the file's query returns the domain without ".com"
SELECT SUBSTRING_INDEX(email, '@', -1) AS email_domain, COUNT(*) AS count
FROM Emails
WHERE email LIKE '%.com'
GROUP BY email_domain
ORDER BY email_domain;

-- @3089 the file has no complete solution
WITH feb AS (
    SELECT post_id, user_id, post_date
    FROM Posts
    WHERE post_date BETWEEN '2024-02-01' AND '2024-02-28'
),
win AS (
    SELECT user_id,
           COUNT(*) OVER (PARTITION BY user_id ORDER BY post_date
                          RANGE BETWEEN CURRENT ROW AND INTERVAL 6 DAY FOLLOWING) AS in_7_days,
           COUNT(*) OVER (PARTITION BY user_id) / 4 AS weekly
    FROM feb
)
SELECT user_id, MAX(in_7_days) AS max_7day_posts, MAX(weekly) AS avg_weekly_posts
FROM win
GROUP BY user_id
HAVING max_7day_posts >= 2 * avg_weekly_posts
ORDER BY user_id;

-- @3124 the file's DENSE_RANK returns more than three calls when durations tie above the third
SELECT c.first_name, r.type, TIME_FORMAT(SEC_TO_TIME(r.duration), '%H:%i:%s') AS duration_formatted
FROM (
    SELECT contact_id, type, duration, RANK() OVER (PARTITION BY type ORDER BY duration DESC) AS rk
    FROM Calls
) r
JOIN Contacts c ON c.id = r.contact_id
WHERE rk <= 3
ORDER BY r.type DESC, r.duration DESC, c.first_name DESC;

-- @3126 the file's LEAD pairs a start with the next event, which is wrong for sessions that overlap (as in the example)
SELECT FLOOR(SUM(IF(session_status = 'stop', 1, -1) * TIMESTAMPDIFF(SECOND, '2000-01-01', status_time)) / 86400)
       AS total_uptime_days
FROM Servers;

-- @3156 the file's query counts overlaps pairwise (wrong for three or more tasks) and has no ORDER BY
WITH ev AS (
    SELECT employee_id, start_time AS t, 1 AS d FROM Tasks
    UNION ALL
    SELECT employee_id, end_time, -1 FROM Tasks
),
run AS (
    SELECT employee_id, t,
           SUM(d) OVER (PARTITION BY employee_id ORDER BY t, d
                        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS open_tasks,
           LEAD(t) OVER (PARTITION BY employee_id ORDER BY t, d) AS next_t
    FROM ev
)
SELECT employee_id,
       FLOOR(SUM(IF(open_tasks > 0, TIMESTAMPDIFF(SECOND, t, next_t), 0)) / 3600) AS total_task_hours,
       MAX(open_tasks) AS max_concurrent_tasks
FROM run
GROUP BY employee_id
ORDER BY employee_id;

-- @3166 the file's methods round hours before dividing or cut seconds
WITH lots AS (
    SELECT car_id, lot_id, SUM(fee_paid) AS fee,
           SUM(TIMESTAMPDIFF(SECOND, entry_time, exit_time)) AS secs
    FROM ParkingTransactions
    GROUP BY car_id, lot_id
),
ranked AS (
    SELECT lots.*, ROW_NUMBER() OVER (PARTITION BY car_id ORDER BY secs DESC, lot_id) AS rn
    FROM lots
)
SELECT car_id, SUM(fee) AS total_fee_paid,
       ROUND(SUM(fee) * 3600 / SUM(secs), 2) AS avg_hourly_fee,
       MAX(IF(rn = 1, lot_id, NULL)) AS most_time_lot
FROM ranked
GROUP BY car_id
ORDER BY car_id;

-- @3182 the file's query has no ORDER BY, which the statement requires
SELECT s.student_id
FROM students s
JOIN courses c ON c.major = s.major
LEFT JOIN enrollments e
  ON e.student_id = s.student_id AND e.course_id = c.course_id AND e.grade = 'A'
GROUP BY s.student_id
HAVING COUNT(DISTINCT c.course_id) = COUNT(DISTINCT e.course_id)
ORDER BY s.student_id;

-- @3204 plain aggregates instead of the file's recursive m2
SELECT BIT_AND(permissions) AS common_perms, BIT_OR(permissions) AS any_perms
FROM user_permissions;

-- @3214 the file's LAG takes the last year with sales, not the previous calendar year
WITH y AS (
    SELECT YEAR(transaction_date) AS year, product_id, SUM(spend) AS spend
    FROM user_transactions
    GROUP BY YEAR(transaction_date), product_id
)
SELECT c.year, c.product_id, c.spend AS curr_year_spend, p.spend AS prev_year_spend,
       ROUND(100 * (c.spend - p.spend) / NULLIF(p.spend, 0), 2) AS yoy_rate
FROM y c
LEFT JOIN y p ON p.product_id = c.product_id AND p.year = c.year - 1
ORDER BY c.product_id, c.year;

-- @3262 the file's m1 also counts shifts that only touch (end_time equal to the next start_time)
SELECT a.employee_id, COUNT(*) AS overlapping_shifts
FROM EmployeeShifts a
JOIN EmployeeShifts b
  ON b.employee_id = a.employee_id
 AND a.start_time < b.start_time
 AND a.end_time > b.start_time
GROUP BY a.employee_id
ORDER BY a.employee_id;

-- @3368 MySQL has no SPLIT(); the file has no working solution
WITH RECURSIVE walk AS (
    SELECT content_id, content_text, 1 AS i,
           CAST(UPPER(LEFT(content_text, 1)) AS CHAR(2000)) AS done
    FROM user_content
    UNION ALL
    SELECT content_id, content_text, i + 1,
           CONCAT(done, IF(SUBSTRING(content_text, i, 1) = ' ',
                           UPPER(SUBSTRING(content_text, i + 1, 1)),
                           LOWER(SUBSTRING(content_text, i + 1, 1))))
    FROM walk
    WHERE i < CHAR_LENGTH(content_text)
)
SELECT content_id, content_text AS original_text, done AS converted_text
FROM walk
WHERE i >= CHAR_LENGTH(content_text);

-- @3384 the file's methods turn minutes above 59 into an invalid TIME
SELECT f.team_name,
       IF(p.time_stamp <= '45:00', 1, 2) AS half_number,
       SUM(IF(f.team_name = t.team_name, 1, -1)) AS dominance
FROM Passes p
JOIN Teams f ON f.player_id = p.pass_from
JOIN Teams t ON t.player_id = p.pass_to
GROUP BY f.team_name, half_number
ORDER BY f.team_name, half_number;

-- @A023 the file's m1 accepts a city with a single day and NULL cases
SELECT city
FROM (
    SELECT city, cases, LAG(cases) OVER (PARTITION BY city ORDER BY days) AS prev_cases,
           ROW_NUMBER() OVER (PARTITION BY city ORDER BY days) AS rn
    FROM covid
) t
GROUP BY city
HAVING COUNT(*) > 1
   AND SUM(rn > 1 AND COALESCE(cases <= prev_cases, 1)) = 0;
-- @1364 kept from a hand fix in the app
SELECT
    i.invoice_id,
    c.customer_name,
    i.price,
    COUNT(co.user_id) AS contacts_cnt,
    COUNT(CASE WHEN co.contact_email IN (SELECT email FROM customers) THEN 1 END) AS trusted_contacts_cnt
FROM Invoices i
LEFT JOIN Customers c
ON i.user_id = c.customer_id
LEFT JOIN Contacts co
ON c.customer_id = co.user_id
GROUP BY
    i.invoice_id,
    c.customer_name,
    i.price
ORDER BY
    i.invoice_id;
-- @1555 kept from a hand fix in the app
SELECT  u.user_id, u.user_name,
    u.credit + COALESCE(SUM(IF(t.paid_to = u.user_id, t.amount, 0) - IF(t.paid_by = u.user_id, t.amount, 0)), 0) AS credit,
    IF(u.credit + COALESCE(SUM(IF(t.paid_to = u.user_id, t.amount, 0) - IF(t.paid_by = u.user_id, t.amount, 0)), 0) < 0, 'Yes', 'No') AS credit_limit_breached
FROM Users u
LEFT JOIN Transaction t
ON u.user_id = t.paid_by OR u.user_id = t.paid_to
GROUP BY u.user_id, u.user_name, u.credit;
-- @2159 ordered by the source row order of the first column
WITH cte1 AS (
    SELECT
        first_col,
        ROW_NUMBER() OVER (ORDER BY first_col) AS rnk1
    FROM Data
),
cte2 AS (
    SELECT
        second_col,
        ROW_NUMBER() OVER (ORDER BY second_col DESC) AS rnk2
    FROM Data
)
SELECT
    cte1.first_col,
    cte2.second_col
FROM cte1
JOIN cte2
ON cte1.rnk1 = cte2.rnk2
ORDER BY cte1.rnk1;
-- @2298 kept from a hand fix in the app
WITH cte as (
    SELECT DAYOFWEEK(submit_date) as dayname
    FROM Tasks
)
SELECT COALESCE(SUM(CASE WHEN dayname IN (1,7) THEN 1 ELSE 0 END), 0) AS weekend_cnt,
       COALESCE(SUM(CASE WHEN dayname NOT IN (1,7) THEN 1 ELSE 0 END), 0) AS working_cnt
FROM cte;
-- @2988 kept from a hand fix in the app
WITH cte as(
    SELECT dep_id, COUNT(*) as cnt
    FROM Employees
    GROUP BY dep_id
)
SELECT e.emp_name as manager_name, e.dep_id
FROM cte as c
JOIN Employees as e
ON c.dep_id = e.dep_id
AND position = 'Manager' and cnt = (SELECT MAX(cnt) FROM cte)
ORDER BY e.dep_id;
-- @3188 kept from a hand fix in the app
WITH T AS (
    SELECT student_id
    FROM enrollments
    GROUP BY 1
    HAVING AVG(GPA) >= 2.5
)
SELECT student_id
FROM T
    JOIN students USING (student_id)
    JOIN courses USING (major)
    LEFT JOIN enrollments USING (student_id, course_id)
GROUP BY 1
HAVING
    SUM(mandatory = 'yes' AND grade = 'A') = SUM(mandatory = 'yes')
    AND SUM(mandatory = 'no' AND grade IS NOT NULL) = SUM(mandatory = 'no' AND grade IN ('A', 'B'))
    AND COUNT(DISTINCT IF(mandatory = 'no' AND grade IS NOT NULL, course_id, NULL)) >= 2
ORDER BY 1;
-- @A025 a NULL mark must not count as 'same marks'
SELECT student_id
FROM exams
WHERE subject IN ('Chemistry', 'Physics')
GROUP BY student_id
HAVING COUNT(DISTINCT subject) = 2
   AND COUNT(DISTINCT marks) = 1
   AND COUNT(marks) = COUNT(*);
