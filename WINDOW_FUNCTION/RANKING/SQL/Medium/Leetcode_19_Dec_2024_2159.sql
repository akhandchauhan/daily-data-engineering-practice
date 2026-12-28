-- 2159. Order Two Columns Independently

-- Table: Data
-- +-------------+------+
-- | Column Name | Type |
-- +-------------+------+
-- | first_col   | int  |
-- | second_col  | int  |
-- +-------------+------+
-- There is no primary key for this table and it may contain duplicates.

-- Write an SQL query to independently:
-- order first_col in ascending order.
-- order second_col in descending order.
-- The query result format is in the following example.

-- Example 1:
-- Input: 
-- Data table:
-- +-----------+------------+
-- | first_col | second_col |
-- +-----------+------------+
-- | 4         | 2          |
-- | 2         | 3          |
-- | 3         | 1          |
-- | 1         | 4          |
-- +-----------+------------+
-- Output: 
-- +-----------+------------+
-- | first_col | second_col |
-- +-----------+------------+
-- | 1         | 4          |
-- | 2         | 3          |
-- | 3         | 2          |
-- | 4         | 1          |

drop table if exists Data;
CREATE TABLE Data (
    first_col INT,
    second_col INT
);

INSERT INTO Data (first_col, second_col) VALUES
(4, 2),
(2, 3),
(3, 1),
(1, 4);

-- m1 28 Dec, 2026
WITH 
    first_col_info AS (
    SELECT
        first_col,
        ROW_NUMBER() OVER(
            ORDER BY first_col
        ) AS first_rank
    FROM
        Data
 ),
 second_col_info AS (
     SELECT
         second_col,
         ROW_NUMBER() OVER(
               ORDER BY second_col DESC
         ) AS second_rank
     FROM
         data
 )
SELECT
    fci.first_col,
    sci.second_col
FROM
     first_col_info fci
JOIN
    second_col_info sci
ON
    fci.first_rank=sci.second_rank
ORDER BY
    fci.first_rank,
    sci.second_rank ;
   

-- improve: ORDER BY first_ranking, second_ranking sorts whole rows, so second_col stays paired with first_col; rank each column in its own CTE and join on the rank
-- m2 = wrong query

WITH data_ranking AS (
    SELECT 
            first_col,
            second_col,
            ROW_NUMBER() OVER(ORDER BY first_col) AS first_ranking,
            ROW_NUMBER() OVER(ORDER BY second_col DESC) AS second_ranking
    FROM Data 
)
SELECT first_col,
        second_col
FROM data_ranking
ORDER BY first_ranking,
         second_ranking ;