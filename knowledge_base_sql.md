# SQL Knowledge Base

Short interview learnings from solved problems. One idea each, plain language.

**Always think through every condition and CTE as an intermediate result.** For each `WHERE`, join, CTE or subquery, write down the table it produces and check which rows survive before trusting the final output.

## DATE_TIME

### 1. MONTH() over MONTHNAME() for month logic
_LeetCode 3564_

`MONTHNAME()` follows the server setting `lc_time_names` (December vs décembre), so a name match breaks on a non-English server. `MONTH()` is always a number.

```sql
CASE WHEN MONTH(sale_date) IN (12, 1, 2) THEN 'Winter' ... END
```

### 2. Compare months with date math, not MONTH() + 1
_LeetCode 1843_

`MONTH(next) = MONTH(cur) + 1` fails at the year boundary (Dec is 12, Jan is 1, not 13). `TIMESTAMPDIFF` works across years.

```sql
AND TIMESTAMPDIFF(MONTH, a.month_start, b.month_start) = 1
```

### 25. Filter dates with a range, not YEAR(col) = 2020
_LeetCode 1511_

A function on the column hides it from the index, so MySQL scans every row. A half-open range gives the same rows and can use the index.

```sql
WHERE order_date >= '2020-06-01' AND order_date < '2020-08-01'
```

## GROUP BY

### 3. What HAVING can reference
_general_

`HAVING` can use aggregates freely. A bare column must be a `GROUP BY` column, or MySQL errors. Plain row conditions go in `WHERE`, which filters before grouping. MySQL also lets `HAVING` use `SELECT` aliases (standard SQL does not).

```sql
SELECT category, SUM(amount) AS total
FROM sales
WHERE category = 'Tech'        -- row filter, before grouping
GROUP BY category
HAVING SUM(amount) > 1000;     -- aggregate filter, after grouping
-- HAVING amount > 100  ->  ERROR 1054 (amount is not a group key)
```

### 8. Round once at the end, not before subtracting
_LeetCode 3601_

Rounding each part first can shift the result by 0.01: `ROUND(13.3333 - 11.2374, 2)` is 2.10, but `ROUND(13.3333, 2) - ROUND(11.2374, 2)` is 2.09.

```sql
ROUND(second_half_avg - first_half_avg, 2)
```

### 9. AVG(CASE WHEN ...) compares two groups in one GROUP BY
_LeetCode 3601_

`AVG` skips NULLs, so `AVG(CASE WHEN cond THEN x END)` averages only the matching rows. Two of them in one `GROUP BY` put both halves side by side with no pivot CTE. A group missing one half gets NULL and drops out in `HAVING`.

```sql
SELECT driver_id,
       AVG(CASE WHEN MONTH(trip_date) <= 6 THEN distance_km / fuel_consumed END) AS h1,
       AVG(CASE WHEN MONTH(trip_date) >  6 THEN distance_km / fuel_consumed END) AS h2
FROM trips
GROUP BY driver_id
HAVING h2 - h1 > 0;
```

### 16. int / int in MySQL gives a decimal, not an int
_LeetCode 1211_

`5/2` is `2.5000` and `1/3` is `0.3333`: always a decimal with 4 places. For whole-number division use `DIV`.

```sql
SELECT 5/2, 5 DIV 2;   -- 2.5000, 2
```

### 24. "At least X in each month" needs one check per month, not one total
_LeetCode 1511_

`HAVING SUM(spend) >= 100` adds the months together, so 600 plus 20 passes. Put one `SUM(CASE WHEN month ...)` per month in `HAVING`.

```sql
HAVING SUM(CASE WHEN MONTH(order_date) = 6 THEN quantity * price ELSE 0 END) >= 100
   AND SUM(CASE WHEN MONTH(order_date) = 7 THEN quantity * price ELSE 0 END) >= 100
```

## JOIN

### 4. COUNT(*) vs COUNT(column) after a LEFT JOIN
_LeetCode 580_

An unmatched left row still gives one row of NULLs. `COUNT(*)` counts it (Law shows 1), `COUNT(s.student_id)` skips it (0). `COUNT` never returns NULL, but `SUM`, `AVG`, `MAX`, `MIN` do on no rows, so wrap those in `COALESCE`. If you count in a CTE and join it after, the CTE has no row for Law, so you need `COALESCE` there too.

```sql
SELECT d.dept_name, COUNT(s.student_id) AS student_number   -- Law = 0
FROM Department d
LEFT JOIN Student s ON d.dept_id = s.dept_id
GROUP BY d.dept_id, d.dept_name;
```

### 5. Keep every join LEFT in a chain
_LeetCode 2372_

A later `INNER JOIN` drops the NULL row an earlier `LEFT JOIN` kept (`NULL = s.customer_id` is never true), so the chain behaves as `INNER`. To keep a row with no match, every join after the first must be `LEFT`.

```sql
SELECT sp.name, COALESCE(SUM(s.price), 0) AS total
FROM Salesperson sp
LEFT JOIN Customer c ON sp.salesperson_id = c.salesperson_id
LEFT JOIN Sales s    ON s.customer_id = c.customer_id   -- must stay LEFT
GROUP BY sp.salesperson_id, sp.name;
```

### 6. Ratio per group after a LEFT JOIN: count distinct keys on both sides
_LeetCode 1132_

For "percent of left rows that have a match": `COUNT` skips the NULLs of unmatched rows, so the top counts matched keys and the bottom counts all left keys. Add `DISTINCT` when the left key can repeat. Do not add join conditions the spec does not state.

```sql
COUNT(DISTINCT r.post_id) * 100.0 / COUNT(DISTINCT a.post_id) AS pct
```

### 15. Start from the fact table when joining
_LeetCode 1077_

Start `FROM` the table the question reports on (many rows per key) and join the lookup table onto it. Starting from the lookup with a `LEFT JOIN` keeps lookup rows with no fact row, which come back as an unwanted `NULL` group.

```sql
FROM Project p                       -- fact table first
JOIN Employee e ON p.employee_id = e.employee_id
-- not: FROM Employee e LEFT JOIN Project p   (adds a NULL project row)
```

### 18. CROSS JOIN builds a skeleton of every date x platform
_LeetCode 1127_

A subquery in `FROM` needs an outer `SELECT` and a mandatory alias. `CROSS JOIN` pairs every row with every row (M x N), so you keep a row for every date-platform pair even when some have no data. `UNION` adds a manual `'both'` row.

```sql
SELECT *
FROM (SELECT DISTINCT spend_date FROM spending) AS a
CROSS JOIN (SELECT DISTINCT platform FROM spending
            UNION
            SELECT 'both') AS b;
```

## WINDOW_FUNCTION

### 7. LEAD over filtered rows finds the next qualifying row
_LeetCode 1843_

Filter with `WHERE` first, then `LEAD` runs on what remains. A gap month now shows up as a difference greater than 1.

```sql
SELECT account_id, month_start,
       LEAD(month_start) OVER (PARTITION BY account_id ORDER BY month_start) AS nxt
FROM monthly
WHERE credited_amt > max_income      -- filter first, so LEAD skips the gaps
```

### 10. Window SUM vs GROUP BY total joined later
_LeetCode 3808_

`SUM(cnt) OVER (PARTITION BY user_id)` puts the per-user total on every row with no join, and `ROW_NUMBER` picks one row per user even on ties. A second `GROUP BY` joined back on `cnt = MAX` returns two rows when two values tie.

```sql
SUM(reaction_cnt) OVER (PARTITION BY user_id) AS total_cnt,
ROW_NUMBER() OVER (PARTITION BY user_id ORDER BY reaction_cnt DESC) AS rn
```

### 11. Forward-fill NULLs: running COUNT(col) as a group id
_LeetCode 2388_

`COUNT(col)` skips NULLs, so a running count rises only on non-null rows. Each NULL then shares a group id with the last non-null above it, and `FIRST_VALUE` fills the group.

```sql
WITH S AS (SELECT *, ROW_NUMBER() OVER () AS rk FROM t),
     T AS (SELECT *, COUNT(drink) OVER (ORDER BY rk) AS gid FROM S)
SELECT id, FIRST_VALUE(drink) OVER (PARTITION BY gid ORDER BY rk) AS drink
FROM T
ORDER BY rk;
```

### 12. "Previous row" without a sort key is scan order, and a PK changes it
_LeetCode 2388_

`ROW_NUMBER() OVER ()` just freezes the engine's scan order. With no PK that is insertion order, but adding `PRIMARY KEY (id)` makes InnoDB scan by id and the results silently change. In an interview, ask what defines the order.

### 13. MySQL 8 has no `IGNORE NULLS`
_LeetCode 2388_

`LAST_VALUE(col IGNORE NULLS)` is a one-line forward fill in Oracle, Snowflake and BigQuery, but not in MySQL 8. Use the running-count group id from entry 11.

### 19. ROWS counts rows, RANGE with INTERVAL counts days
_LeetCode 1321_

`ROWS BETWEEN 6 PRECEDING` means the last 7 rows, so a missing date stretches the window past 7 days. `RANGE BETWEEN INTERVAL 6 DAY PRECEDING` means the last 7 calendar days. With `RANGE`, divide by 7 yourself instead of using `AVG`.

```sql
SUM(amount) OVER (ORDER BY visited_on RANGE BETWEEN INTERVAL 6 DAY PRECEDING AND CURRENT ROW)
```

### 21. MAX(SUM(x)) OVER () puts the top group total on every row
_LeetCode 1082_

A window function runs after `GROUP BY`, so it can wrap an aggregate. `MAX(SUM(price)) OVER ()` gives the biggest group total on every group row, with no subquery. Compare against it in an outer query, since a window cannot go in `WHERE`.

```sql
WITH sales_info AS (
    SELECT
        seller_id,
        SUM(price) AS total_price,
        MAX(SUM(price)) OVER() AS max_price
    FROM Sales
    GROUP BY seller_id
)
SELECT seller_id
FROM sales_info
WHERE total_price = max_price;
```

### 22. ROW_NUMBER() is unsigned, so subtracting ranks needs CAST(... AS SIGNED)
_LeetCode 2175_

`ROW_NUMBER()`, `RANK()` and `DENSE_RANK()` return unsigned numbers, and unsigned minus anything is unsigned. A negative result then fails with error 1690, so cast both sides.

```sql
-- error 1690: BIGINT UNSIGNED value is out of range
SELECT ROW_NUMBER() OVER(ORDER BY a) - ROW_NUMBER() OVER(ORDER BY b) FROM t;

-- works
SELECT
    CAST(ROW_NUMBER() OVER(ORDER BY a) AS SIGNED) -
    CAST(ROW_NUMBER() OVER(ORDER BY b) AS SIGNED)
FROM t;
```

### 27. COUNT(*) OVER (PARTITION BY ...) finds shared or unique values without a self-join
_LeetCode 585_

`COUNT(*) OVER (PARTITION BY col)` puts the group size on every row. Keep `> 1` for values that repeat, and `= 1` for values that appear once. This replaces a self-join, which compares every row with every other.

```sql
SELECT
    pid,
    COUNT(*) OVER(PARTITION BY tiv_2015) AS c15,
    COUNT(*) OVER(PARTITION BY lat, lon) AS cloc
FROM Insurance;
-- pid 1: c15 = 3, cloc = 1   -> shared tiv_2015, unique city
-- pid 2: c15 = 1, cloc = 2   -> fails both rules
```

### 28. "Nth row, or the only row if there is just one": rank = N OR count = 1
_LeetCode 1369_

Rank each group and also put the group size on every row with `COUNT(*) OVER`. Keep rows where the rank is N, or where the group has a single row. Sort descending so rank 2 means second most recent, not second earliest.

```sql
DENSE_RANK() OVER(PARTITION BY username ORDER BY startdate DESC) AS rnk,
COUNT(*)     OVER(PARTITION BY username)                         AS cnt
...
WHERE rnk = 2 OR cnt = 1
-- 4 activities -> the 2nd newest, 1 activity -> that one
```

## STRING

### 17. Collation mismatch error: literals use the server default
_LeetCode 1127_

A string literal gets the server default collation (`utf8mb4_0900_ai_ci`), but a column may use another (`utf8mb4_unicode_ci`). Comparing the two in a join raises "Illegal mix of collations". Give the literal the column's collation.

```sql
SELECT 'both' COLLATE utf8mb4_unicode_ci
```

### 26. CONCAT on FLOAT columns keeps only about 6 digits
_LeetCode 585_

`CONCAT(lat, '-', lon)` turns a `FLOAT` into a string with about 6 significant digits, so two different values can become the same key. Compare the columns directly instead.

```sql
-- 10.123456 and 10.123457 both give '10.1235-5'
SELECT CONCAT(lat, '-', lon) FROM t;

-- safe
ON a.lat = b.lat AND a.lon = b.lon
```

## WHERE

### 14. Divide by zero is NULL in MySQL, and the row silently drops
_LeetCode 2026_

`0/0` returns NULL, not an error, and `NULL < 60` is not true, so `WHERE` removes the row with no warning.

```sql
-- likes=0, dislikes=0 -> (likes/(likes+dislikes))*100 is NULL -> filtered out
```

### 20. No matching rows gives an empty result, not NULL
_LeetCode 176_

A plain `SELECT ... WHERE` with no match returns zero rows. If the problem wants NULL, force exactly one output row: wrap the query as a scalar subquery, or use an aggregate with no `GROUP BY`. On empty input, an aggregate returns NULL (`COUNT` returns 0).

Example: the "second highest salary" problem on a table with one salary (100), so no row has rank 2.

| query | result |
|---|---|
| `SELECT salary FROM s WHERE rnk = 2` | **0 rows** (fails) |
| `SELECT (SELECT salary FROM s WHERE rnk = 2 LIMIT 1)` | 1 row: NULL |
| `SELECT MAX(salary) FROM s WHERE rnk = 2` | 1 row: NULL |
| `SELECT MAX(CASE WHEN rnk = 2 THEN salary END) FROM s` | 1 row: NULL |

```sql
SELECT MAX(salary) AS SecondHighestSalary FROM s WHERE rnk = 2;
```

`MAX` is safe here because under `DENSE_RANK` every row with rank 2 has the same salary. `IFNULL(..., NULL)` adds nothing.
