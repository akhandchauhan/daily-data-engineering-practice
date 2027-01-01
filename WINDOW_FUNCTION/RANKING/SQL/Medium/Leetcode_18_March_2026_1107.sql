-- 1107. New Users Daily Count

-- Table: Traffic
-- +---------------+---------+
-- | Column Name   | Type    |
-- +---------------+---------+
-- | user_id       | int     |
-- | activity      | enum    |
-- | activity_date | date    |
-- +---------------+---------+
-- There is no primary key for this table, it may have duplicate rows.
-- The activity column is an ENUM type of ('login', 'logout', 'jobs', 
--'groups', 'homepage').

-- Write an SQL query that reports for every date within at most 90 days 
--from today, the number of users that logged in for the first time on that 
--date. Assume today is 2019-06-30.
-- The query result format is in the following example:

-- Traffic table:
-- +---------+----------+---------------+
-- | user_id | activity | activity_date |
-- +---------+----------+---------------+
-- | 1       | login    | 2019-05-01    |
-- | 1       | homepage | 2019-05-01    |
-- | 1       | logout   | 2019-05-01    |
-- | 2       | login    | 2019-06-21    |
-- | 2       | logout   | 2019-06-21    |
-- | 3       | login    | 2019-01-01    |
-- | 3       | jobs     | 2019-01-01    |
-- | 3       | logout   | 2019-01-01    |
-- | 4       | login    | 2019-06-21    |
-- | 4       | groups   | 2019-06-21    |
-- | 4       | logout   | 2019-06-21    |
-- | 5       | login    | 2019-03-01    |
-- | 5       | logout   | 2019-03-01    |
-- | 5       | login    | 2019-06-21    |
-- | 5       | logout   | 2019-06-21    |
-- +---------+----------+---------------+
-- Result table:
-- +------------+-------------+
-- | login_date | user_count  |
-- +------------+-------------+
-- | 2019-05-01 | 1           |
-- | 2019-06-21 | 2           |
-- +------------+-------------+
-- Note that we only care about dates with non zero user count.
-- The user with id 5 first logged in on 2019-03-01 so he's not counted on 2019-06-21.
DROP TABLE IF EXISTS Traffic;

CREATE TABLE Traffic (
    user_id INT,
    activity VARCHAR(50),
    activity_date DATE
);

INSERT INTO Traffic (user_id, activity, activity_date) VALUES
(1, 'login', '2019-05-01'),
(1, 'homepage', '2019-05-01'),
(1, 'logout', '2019-05-01'),
(2, 'login', '2019-06-21'),
(2, 'logout', '2019-06-21'),
(3, 'login', '2019-01-01'),
(3, 'jobs', '2019-01-01'),
(3, 'logout', '2019-01-01'),
(4, 'login', '2019-06-21'),
(4, 'groups', '2019-06-21'),
(4, 'logout', '2019-06-21'),
(5, 'login', '2019-03-01'),
(5, 'logout', '2019-03-01'),
(5, 'login', '2019-06-21'),
(5, 'logout', '2019-06-21');

-- improve: output column is activity_date but the problem asks for login_date; alias it (AS login_date)
-- m1
WITH user_info AS (
    SELECT 
            user_id,
            activity_date,
            ROW_NUMBER() OVER(PARTITION BY user_id ORDER BY activity_date) AS user_activity_rank
    FROM Traffic
    WHERE activity = 'login'
)
SELECT 
        activity_date,
        COUNT(user_id) AS user_count
FROM user_info
WHERE user_activity_rank = 1
AND activity_date between DATE_ADD('2019-06-30',  INTERVAL - 90 DAY) AND '2019-06-30'
GROUP BY activity_date;

-- improve: output column is activity_date but the problem asks for login_date; alias it (AS login_date)
-- m2
WITH user_info AS (
    SELECT 
            user_id,
            MIN(activity_date) AS activity_date
    FROM Traffic
    WHERE activity = 'login'
    GROUP BY user_id
)
SELECT 
        activity_date,
        COUNT(user_id) AS user_count
FROM user_info
WHERE activity_date between DATE_SUB('2019-06-30', INTERVAL 90 DAY) AND '2019-06-30'
GROUP BY activity_date;


--m3 1 Jan, 2027
WITH 
    user_login_info AS (
    SELECT
        user_id,
        activity,
        activity_date,
        ROW_NUMBER() OVER(
            PARTITION BY user_id
            ORDER BY activity_date
        ) AS user_activity_rank
    FROM
        Traffic
    WHERE
        activity='login'
)

SELECT
    activity_date AS login_date,
    COUNT(user_id) AS user_count
FROM
    user_login_info
WHERE
    user_activity_rank=1
AND
    activity_date >= DATE_SUB('2019-06-30', INTERVAL 90 DAY)
AND
    activity_date <= '2019-06-30'
GROUP BY
    activity_date ;