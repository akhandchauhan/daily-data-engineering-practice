-- 2308. Arrange Table by Gender

-- Table: Genders
-- +-------------+---------+
-- | Column Name | Type    |
-- +-------------+---------+
-- | user_id     | int     |
-- | gender      | varchar |
-- +-------------+---------+
-- user_id is the primary key for this table.
-- gender is ENUM of type 'female', 'male', or 'other'.
-- Each row in this table contains the ID of a user and their gender.
-- The table has an equal number of 'female', 'male', and 'other'.

-- Write an SQL query to rearrange the Genders table such that the rows alternate between
-- 'female', 'other', and 'male' in order. The table should be rearranged such that the IDs
-- of each gender are sorted in ascending order.
-- Return the result table in the mentioned order.
-- The query result format is shown in the following example.

-- Example 1:
-- Input:
-- Genders table:
-- +---------+--------+
-- | user_id | gender |2nd rank, 1st rank
-- +---------+--------+
-- | 4       | male   |2 1
-- | 7       | female |0 2
-- | 2       | other  |1 2
-- | 5       | male   |2 2
-- | 3       | female |0 1
-- | 8       | male   |2 3
-- | 6       | other  |1 3
-- | 1       | other  |1 1
-- | 9       | female |0 3
-- +---------+--------+
-- Output:
-- +---------+--------+
-- | user_id | gender |
-- +---------+--------+
-- | 3       | female |0
-- | 1       | other  |1
-- | 4       | male   |2
-- | 7       | female |0
-- | 2       | other  |1
-- | 5       | male   |2
-- | 9       | female |0
-- | 6       | other  |1
-- | 8       | male   |2
-- +---------+--------+
-- Explanation:
-- Female gender: IDs 3, 7, and 9.
-- Other gender: IDs 1, 2, and 6.
-- Male gender: IDs 4, 5, and 8.
-- We arrange the table alternating between 'female', 'other', and 'male'.

CREATE TABLE Genders (
    user_id INT PRIMARY KEY,
    gender ENUM('female', 'male', 'other')
);
INSERT INTO Genders (user_id, gender)
VALUES
(4, 'male'),
(7, 'female'),
(2, 'other'),
(5, 'male'),
(3, 'female'),
(8, 'male'),
(6, 'other'),
(1, 'other'),
(9, 'female');

WITH cte AS (
    SELECT 
        user_id,
        gender,
        RANK() OVER(
            PARTITION BY gender 
            ORDER BY user_id
        ) AS rnk1,
        CASE 
            WHEN gender='female' THEN 0 
            WHEN gender='other' THEN 1
            ELSE 2 
        END AS rnk2
    FROM 
        Genders
)
SELECT
    user_id,
    gender
FROM 
    cte
ORDER BY 
    rnk1,
    rnk2 ;
