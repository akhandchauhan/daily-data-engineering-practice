-- 1369. Get the Second Most Recent Activity

-- Table: UserActivity
-- +---------------+---------+
-- | Column Name   | Type    |
-- +---------------+---------+
-- | username      | varchar |
-- | activity      | varchar |
-- | startDate     | Date    |
-- | endDate       | Date    |
-- +---------------+---------+
-- This table does not contain primary key.
-- This table contain information about the activity performed of each user in a period of time.
-- A person with username performed a activity from startDate to endDate.

-- Write an SQL query to show the second most recent activity of each user.
-- If the user only has one activity, return that one.
-- A user can't perform more than one activity at the same time. Return the result table in any order.
-- The query result format is in the following example:

-- UserActivity table:
-- +------------+--------------+-------------+-------------+
-- | username   | activity     | startDate   | endDate     |
-- +------------+--------------+-------------+-------------+
-- | Alice      | Travel       | 2020-02-12  | 2020-02-20  |
-- | Alice      | Dancing      | 2020-02-21  | 2020-02-23  |
-- | Alice      | Travel       | 2020-02-24  | 2020-02-28  |
-- | Bob        | Travel       | 2020-02-11  | 2020-02-18  |
-- +------------+--------------+-------------+-------------+
-- Result table:
-- +------------+--------------+-------------+-------------+
-- | username   | activity     | startDate   | endDate     |
-- +------------+--------------+-------------+-------------+
-- | Alice      | Dancing      | 2020-02-21  | 2020-02-23  |
-- | Bob        | Travel       | 2020-02-11  | 2020-02-18  |
-- +------------+--------------+-------------+-------------+

-- The most recent activity of Alice is Travel from 2020-02-24 to 2020-02-28, before that she was dancing from 2020-02-21 to 2020-02-23.
-- Bob only has one record, we just take that one.

DROP TABLE IF EXISTS UserActivity;

CREATE TABLE UserActivity (
    username VARCHAR(50),
    activity VARCHAR(50),
    startDate DATE,
    endDate DATE
);

INSERT INTO UserActivity (username, activity, startDate, endDate)
VALUES
('Alice', 'Travel', '2020-02-12', '2020-02-20'),
('Alice', 'Dancing', '2020-02-21', '2020-02-23'),
('Alice', 'Travel', '2020-02-24', '2020-02-28'),
('Bob', 'Travel', '2020-02-11', '2020-02-18');

-- improve: ORDER BY startdate in DENSE_RANK() is ascending, so rank 2 is the second earliest, not second most recent (4 activities gives a2 instead of a3, 2 activities returns the later one); use ORDER BY startdate DESC
-- m1
WITH user_info AS (
    SELECT
        username,
        activity,
        startdate,
        enddate,
        DENSE_RANK() OVER(
            PARTITION BY username
            ORDER BY startdate
        ) AS user_activity_rank,
        COUNT(activity) OVER(
            PARTITION BY username
        ) AS user_activity_count
    FROM 
        Useractivity
)
SELECT
    username,
    activity,
    startdate,
    enddate
FROM
    user_info
WHERE
    user_activity_rank=2
    OR (user_activity_count=1 AND user_activity_rank=1)