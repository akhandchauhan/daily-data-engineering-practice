# SQL Knowledge Base

Short interview learnings from solved problems. One idea each, plain language.

## DATE_TIME

### 1. MONTH() over MONTHNAME() for month logic
_LeetCode 3564_

`MONTHNAME()` returns a locale-dependent string (set by `lc_time_names`), so string matches break on a non-English server. `MONTH()` returns 1 to 12, which is locale-proof.

```sql
CASE WHEN MONTH(sale_date) IN (12, 1, 2) THEN 'Winter' ... END
```

## GROUP BY

### 2. What HAVING can reference
_general_

`HAVING` runs once per group, so it can only see things that have one value per group: the `GROUP BY` columns and aggregates like `SUM(...)`. A plain column that is not grouped has many values in a group, so there is nothing to compare, and MySQL errors.

Table `sales(category, amount)`, grouped by `category`:

| HAVING you write | does `amount` need GROUP BY? | result |
|---|---|---|
| `HAVING SUM(amount) > 1000` | no, it is inside `SUM()` | works, returns `Tech 1100` |
| `HAVING category = 'Tech'` | `category` is the group key | works, but belongs in `WHERE` (see below) |
| `HAVING amount > 100` | yes, it is bare, so this fails | `ERROR 1054 Unknown column 'amount' in 'having clause'` |

Key point: a column inside an aggregate (`SUM(amount)`, `COUNT(amount)`) does **not** need to be in `GROUP BY`. That is the normal way to use `HAVING`. Only a bare column, used on its own, has to be a `GROUP BY` column.

WHERE vs HAVING: `HAVING category = 'Tech'` works, but a plain row condition belongs in `WHERE`, not `HAVING`. `WHERE` runs before grouping, so it throws rows out first and there is less to group (usually faster). Keep `HAVING` for aggregate conditions only.

```sql
SELECT category, SUM(amount) AS total
FROM sales
WHERE  category = 'Tech'      -- plain column: filter here, before grouping
GROUP BY category
HAVING SUM(amount) > 1000;    -- aggregate: can only go here, after grouping
```

Caveat: MySQL checks a `HAVING` name against your `SELECT` aliases first, then the grouped columns. If a bare column is also in the `SELECT` list, `HAVING` may use that instead of erroring (a MySQL extra, not standard SQL).
