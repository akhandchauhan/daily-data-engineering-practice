# SQL Knowledge Base

Short interview learnings from solved problems. One idea each, plain language.

## DATE_TIME

### 1. MONTH() over MONTHNAME() for month logic
_LeetCode 3564_

Compare `MONTH()` (a number), not `MONTHNAME()` (a string). `MONTHNAME()` follows the server setting `lc_time_names`, so a name match breaks on a non-English server.

| expression on `2024-12-05` | `lc_time_names='en_US'` | `lc_time_names='fr_FR'` |
|---|---|---|
| `MONTHNAME(d)` | December | décembre |
| `MONTH(d)` | 12 | 12 |

```sql
-- safe on any server
CASE WHEN MONTH(sale_date) IN (12, 1, 2) THEN 'Winter' ... END
-- breaks on fr_FR: MONTHNAME(sale_date) IN ('December', 'January', 'February')
```

### 2. Compare months with date math, not MONTH() + 1
_LeetCode 1843_

`MONTH(next) = MONTH(cur) + 1` fails at the year boundary, because December is 12 and January is 1, not 13. Compare the dates instead with `TIMESTAMPDIFF(MONTH, a, b) = 1`, which works across years.

| cur month | next month | `MONTH(next) = MONTH(cur)+1` | `TIMESTAMPDIFF(MONTH, cur, next) = 1` |
|---|---|---|---|
| 2021-06-01 | 2021-07-01 | true | true |
| 2021-12-01 | 2022-01-01 | **false** | true |

```sql
ON a.account_id = b.account_id
AND TIMESTAMPDIFF(MONTH, a.month_start, b.month_start) = 1   -- safe across years
```

## GROUP BY

### 3. What HAVING can reference
_general_

`HAVING` can use aggregates freely. A bare column needs to be a `GROUP BY` column, or MySQL errors.

Data: `sales(category, amount)` = Tech 600, Tech 500, Toys 200, Toys 150. Grouped by `category`.

| HAVING | result |
|---|---|
| `HAVING SUM(amount) > 1000` | works: `Tech 1100`. `amount` is inside `SUM()`, so it is not in `GROUP BY`. |
| `HAVING category = 'Tech'` | works: `Tech 1100`. `category` is the group key. |
| `HAVING amount > 100` | `ERROR 1054 Unknown column 'amount' in 'having clause'` |

Put plain row conditions in `WHERE`, not `HAVING`. `WHERE` runs before grouping, so it drops rows first and there is less to group.

```sql
SELECT category, SUM(amount) AS total
FROM sales
WHERE  category = 'Tech'      -- plain column: filter before grouping
GROUP BY category
HAVING SUM(amount) > 1000;    -- aggregate: only works after grouping
```

MySQL caveat: `HAVING` looks at `SELECT` aliases first. `SELECT category, MAX(amount) AS amount ... HAVING amount > 550` does not error: `amount` means `MAX(amount)` and returns `Tech 600`. Standard SQL does not allow this.

## JOIN

### 4. COUNT(*) vs COUNT(column) after a LEFT JOIN
_LeetCode 580_

After a `LEFT JOIN`, count a right-table column, not `*`. Law has 0 students, so the join still gives it one row of NULLs. `COUNT(*)` counts that row. `COUNT(s.student_id)` skips the NULL.

Data: `Department` = (1, Engineering), (3, Law). `Student` = (1, dept 1), (2, dept 1).

| expression | Engineering | Law |
|---|---|---|
| `COUNT(*)` | 2 | **1** |
| `COUNT(s.student_id)` | 2 | 0 |
| `IFNULL(COUNT(s.student_id), 0)` | 2 | 0 |
| `SUM(s.student_id)` | 3 | **NULL** |
| `IFNULL(SUM(s.student_id), 0)` | 3 | 0 |

- `COUNT` never returns NULL, so `IFNULL(COUNT(...), 0)` is redundant.
- `SUM`, `AVG`, `MAX`, `MIN` return NULL on no rows, so they need `IFNULL` or `COALESCE`.

```sql
SELECT d.dept_name,
       COUNT(s.student_id) AS student_number   -- Law = 0, no IFNULL needed
FROM Department d
LEFT JOIN Student s ON d.dept_id = s.dept_id
GROUP BY d.dept_id, d.dept_name;
```

Exception: if you count in a CTE first and `LEFT JOIN` it after, the CTE has no row for Law. The join fills in NULL, so you do need `COALESCE`.

| Law's count | value |
|---|---|
| CTE count joined on, raw | NULL |
| `COALESCE(c.n, 0)` | 0 |

### 5. Keep every join LEFT in a chain
_LeetCode 2372_

To keep a row that has no match (Jerry has no customers), every join after the first `LEFT JOIN` must also be `LEFT`. A later `INNER JOIN` throws away the NULL row the earlier `LEFT JOIN` kept, so it behaves as if the whole chain were `INNER`.

Data: `Salesperson` = Alice, Bob, Jerry. Jerry has no customers. Task: total sales per salesperson, 0 if none.

| join chain | Alice | Bob | Jerry |
|---|---|---|---|
| `LEFT`, `LEFT` | 1246 | 1844 | 0 |
| `LEFT`, `INNER` | 1246 | 1844 | row lost |
| `INNER`, `INNER` | 1246 | 1844 | row lost |

```sql
SELECT sp.name, COALESCE(SUM(s.price), 0) AS total
FROM Salesperson sp
LEFT JOIN Customer c ON sp.salesperson_id = c.salesperson_id
LEFT JOIN Sales s    ON s.customer_id = c.customer_id   -- must stay LEFT
GROUP BY sp.salesperson_id, sp.name;
```

Why the second join matters: Jerry's row after the first join has `c.customer_id = NULL`. `NULL = s.customer_id` is never true, so an `INNER JOIN` finds no match and drops him. The `LEFT JOIN` keeps him with NULLs, and `COALESCE` turns his total into 0.

### 6. Ratio per group after a LEFT JOIN: count distinct keys on both sides
_LeetCode 1132_

For "percent of left rows that have a match", use `COUNT(DISTINCT right.key) * 100.0 / COUNT(DISTINCT left.key)`. `COUNT` skips the NULLs from unmatched left rows, so the top counts only matched keys. The bottom counts every left key. Add `DISTINCT` when the left table can repeat a key (duplicate rows, several reporters per post). Do not add join conditions the spec does not state.

Data: spam reports on 07-04 are posts 2 and 4, and only post 2 is in `Removals`.

| expression | value |
|---|---|
| `COUNT(DISTINCT r.post_id)` | 1 |
| `COUNT(DISTINCT a.post_id)` | 2 |
| ratio * 100 | 50 |

```sql
SELECT a.action_date,
       COUNT(DISTINCT r.post_id) * 100.0 / COUNT(DISTINCT a.post_id) AS pct
FROM Actions a
LEFT JOIN Removals r ON a.post_id = r.post_id
WHERE a.action = 'report' AND a.extra = 'spam'
GROUP BY a.action_date;
```

## WINDOW_FUNCTION

### 7. LEAD over filtered rows finds the next qualifying row
_LeetCode 1843_

Filter first with `WHERE`, then use `LEAD` on what remains. `LEAD` now returns the next qualifying month, so a gap month shows up as a difference greater than 1 and drops out.

| over-limit months | `LEAD` | `TIMESTAMPDIFF` | consecutive? |
|---|---|---|---|
| Jan, Feb | Feb | 1 | yes |
| Jan, Mar (Feb below limit) | Mar | 2 | no |

```sql
SELECT account_id, month_start,
       LEAD(month_start) OVER (PARTITION BY account_id ORDER BY month_start) AS nxt
FROM monthly
WHERE credited_amt > max_income      -- filter first, so LEAD skips the gaps
```
