-- 1164. Product Price at a Given Date

-- Table: Products
-- +---------------+---------+
-- | Column Name   | Type    |
-- +---------------+---------+
-- | product_id    | int     |
-- | new_price     | int     |
-- | change_date   | date    |
-- +---------------+---------+
-- (product_id, change_date) is the primary key (combination of columns with unique values) of this table.
-- Each row of this table indicates that the price of some product was changed to a new price at some date.
-- Initially, all products have price 10.

-- Write a solution to find the prices of all products on the date 2019-08-16.
-- Return the result table in any order.
-- The result format is in the following example.

-- Example 1:
-- Input:
-- Products table:
-- +------------+-----------+-------------+
-- | product_id | new_price | change_date |
-- +------------+-----------+-------------+
-- | 1          | 20        | 2019-08-14  |
-- | 2          | 50        | 2019-08-14  |
-- | 1          | 30        | 2019-08-15  |
-- | 1          | 35        | 2019-08-16  |
-- | 2          | 65        | 2019-08-17  |
-- | 3          | 20        | 2019-08-18  |
-- +------------+-----------+-------------+
-- Output:
-- +------------+-------+
-- | product_id | price |
-- +------------+-------+
-- | 2          | 50    |
-- | 1          | 35    |
-- | 3          | 10    |
-- +------------+-------+

DROP TABLE IF EXISTS Products;

CREATE TABLE Products (
    product_id INT,
    new_price INT,
    change_date DATE,
    PRIMARY KEY (product_id, change_date)
);
INSERT INTO Products (product_id, new_price, change_date)
VALUES
(1, 20, '2019-08-14'),
(2, 50, '2019-08-14'),
(1, 30, '2019-08-15'),
(1, 35, '2019-08-16'),
(2, 65, '2019-08-17'),
(3, 20, '2019-08-18');

-- improve: NOT IN (SELECT ... FROM cte) rescans cte and Products; a GROUP BY ... HAVING branch or the LEFT JOIN in m2 reads once
-- m1 16 Mar, 2026
WITH cte AS
(
    SELECT *, RANK() OVER (PARTITION BY product_id ORDER BY change_date DESC) AS r
    FROM Products
    WHERE change_date <= '2019-08-16'
)
SELECT product_id, new_price AS price
FROM cte
WHERE r = 1
UNION
SELECT product_id, 10 AS price
FROM Products
WHERE product_id NOT IN (SELECT product_id FROM cte);

-- m2
WITH product_info AS (
    SELECT
        product_id,
        new_price,
        ROW_NUMBER() OVER(PARTITION BY product_id ORDER BY change_date DESC) AS product_rank
    FROM Products
    WHERE change_date <= '2019-08-16'
)
SELECT
        p.product_id,
        CASE
            WHEN pi.product_id IS NULL THEN 10
            ELSE pi.new_price
        END AS price

FROM (
    SELECT distinct product_id FROM Products
) p
LEFT JOIN product_info pi
ON pi.product_id = p.product_id AND pi.product_rank = 1;

-- improve: COALESCE(new_price, 10) never fires (new_price is never NULL here); branches are disjoint so UNION can be UNION ALL
-- m3
SELECT product_id,
       COALESCE(new_price, 10) AS price
FROM (
    SELECT
        product_id,
        new_price,
        ROW_NUMBER() OVER(
            PARTITION BY product_id
            ORDER BY change_date DESC
        ) AS rn
    FROM Products
    WHERE change_date <= '2019-08-16'
) t
WHERE rn = 1
UNION
SELECT product_id, 10
FROM Products
GROUP BY product_id
HAVING MIN(change_date) > '2019-08-16';

-- m4 20 Dec, 2026
WITH product_info AS (
    SELECT
        product_id,
        new_price,
        change_date,
        ROW_NUMBER() OVER(
            PARTITION BY product_id
            ORDER BY change_date DESC
        ) AS latest_product_rank
    FROM
        Products
    WHERE
        change_date<='2019-08-16'
)
SELECT
    product_id,
    new_price AS price
FROM
    product_info
WHERE
    latest_product_rank=1
UNION ALL
SELECT
    product_id,
    10
FROM Products
GROUP BY
    product_id
HAVING
    SUM(CASE WHEN change_date<='2019-08-16' THEN 1 ELSE 0 END)=0;
