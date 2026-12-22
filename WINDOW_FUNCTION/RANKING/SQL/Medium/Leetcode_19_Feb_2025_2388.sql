-- 2388. Change Null Values in a Table to the Previous Value 
-- Description
-- Table: CoffeeShop
-- +-------------+---------+
-- | Column Name | Type    |
-- +-------------+---------+
-- | id          | int     |
-- | drink       | varchar |
-- +-------------+---------+
-- id is the primary key (column with unique values) for this table.
-- Each row in this table shows the order id and the name of the drink ordered. Some drink rows are nulls.

-- Write a solution to replace the null values of the drink with the name of the 
-- drink of the previous row that is not null. It is guaranteed that the drink on the 
-- first row of the table is not null.

-- Return the result table in the same order as the input.
-- The result format is shown in the following example.

-- Example 1:
-- Input: 
-- CoffeeShop table:
-- +----+-------------------+
-- | id | drink             |
-- +----+-------------------+
-- | 9  | Rum and Coke      |
-- | 6  | null              |
-- | 7  | null              |
-- | 3  | St Germain Spritz |
-- | 1  | Orange Margarita  |
-- | 2  | null              |
-- +----+-------------------+
-- Output: 
-- +----+-------------------+
-- | id | drink             |
-- +----+-------------------+
-- | 9  | Rum and Coke      |
-- | 6  | Rum and Coke      |
-- | 7  | Rum and Coke      |
-- | 3  | St Germain Spritz |
-- | 1  | Orange Margarita  |
-- | 2  | Orange Margarita  |
-- +----+-------------------+

-- Explanation: 
-- For ID 6, the previous value that is not null is from ID 9. We replace the null with "Rum and Coke".
-- For ID 7, the previous value that is not null is from ID 9. We replace the null with "Rum and Coke;.
-- For ID 2, the previous value that is not null is from ID 1. We replace the null with "Orange Margarita".
-- Note that the rows in the output are the same as in the input.

Create table If Not Exists CoffeeShop (id int, drink varchar(20));
Truncate table CoffeeShop;
INSERT INTO CoffeeShop (id, drink) VALUES
('9', 'Rum and Coke'),
('6', NULL),
('7', NULL),
('3', 'St Germain Spritz'),
('1', 'Orange Margarita'),
('2', NULL);


-- improve: final SELECT has no ORDER BY; "previous row" = scan order, which only equals insertion order because the table has no PK (add a PK and it breaks, see review)
-- improve: pin output order with ORDER BY rk on the final SELECT
WITH S AS (
        SELECT *, ROW_NUMBER() OVER () AS rk
        FROM CoffeeShop
    ),
    T AS (
        SELECT *,
            SUM(CASE WHEN drink IS NULL THEN 0 ELSE 1 END) OVER (ORDER BY rk) AS gid
        FROM S
    )
SELECT id,
        MAX(drink) OVER (PARTITION BY gid ORDER BY rk) AS drink
FROM T
ORDER BY rk;

-- m2 @ - User-defined variable
DELIMITER $$
CREATE FUNCTION fill_prev(d VARCHAR(20)) RETURNS VARCHAR(20)
    NOT DETERMINISTIC  -- same input can give different output (result depends on @cur), so MySQL must not cache or assume it
    NO SQL             -- body has no SQL statements that read or write table data (only SET and RETURN)
BEGIN
    IF d IS NOT NULL THEN
        SET @cur = d;
    END IF;
    RETURN @cur;
END$$
DELIMITER ;

SET @cur = NULL;
SELECT id, fill_prev(drink) AS drink
FROM CoffeeShop;

-- improve: ROWS frame with no ORDER BY and no rk column leaves row order implicit; m1 materialises it with ROW_NUMBER() OVER (), so prefer m1's shape
-- improve: SUM(CASE WHEN drink IS NULL THEN 0 ELSE 1 END) == COUNT(drink)
-- m3 14 Dec, 2026
WITH coffee_info AS (
    SELECT
        id,
        drink,
        SUM(CASE WHEN drink IS NULL THEN 0 ELSE 1 END) OVER(
                    ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) 
        AS is_null
    FROM coffeeshop 
)
SELECT
    id,
    MAX(drink) OVER(PARTITION BY is_null) AS drink
FROM coffee_info ;

