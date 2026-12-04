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

## JOIN

### 3. COUNT(*) vs COUNT(column) after a LEFT JOIN, and when IFNULL is needed
_LeetCode 580_

**The problem.** The question wants every department in the answer, even one with no students, shown with a count of 0. A LEFT JOIN keeps the empty department, but how you count decides whether you report 0 or 1, and whether you need `IFNULL` at all.

**What the join produces.** A department with no students still gets one row, with `NULL` in every student column:

| dept_name | student_id |
|---|---|
| Engineering | 1 |
| Engineering | 2 |
| Law | NULL |

Law has no students, but it still takes up one row.

**What each expression does with that row** (Engineering has 2 students, Law has 0):

| expression | Engineering | Law | why |
|---|---|---|---|
| `COUNT(*)` | 2 | **1** | counts rows, and the `NULL` row is still a row |
| `COUNT(s.student_id)` | 2 | 0 | counts non-`NULL` values, so it skips the `NULL` |
| `IFNULL(COUNT(s.student_id), 0)` | 2 | 0 | same result, the `IFNULL` does nothing |
| `SUM(s.student_id)` | 3 | **NULL** | nothing to add up |
| `IFNULL(SUM(s.student_id), 0)` | 3 | 0 | here the `IFNULL` is needed |

**Two rules.**
1. To count matches after a LEFT JOIN, count a column from the right table, `COUNT(s.student_id)`. `COUNT(*)` gives 1 for an empty department.
2. `COUNT` never returns `NULL`. It returns 0 when there is nothing to count, so `IFNULL(COUNT(...), 0)` is redundant. `SUM`, `AVG`, `MAX` and `MIN` do return `NULL` when there is nothing to aggregate, so those are the ones that need `IFNULL` or `COALESCE`.

```sql
SELECT
    d.dept_name,
    COUNT(s.student_id) AS student_number   -- Law = 0, no IFNULL needed
FROM Department d
LEFT JOIN Student s
    ON d.dept_id = s.dept_id
GROUP BY d.dept_id, d.dept_name;
```

**When `COALESCE` is needed in this same problem.** If you count first and join second (a CTE that counts students per `dept_id`, then `LEFT JOIN` it onto `Department`), Law has no row in the CTE. The join fills its count with `NULL`, and now you do need `COALESCE(si.student_number, 0)`.

| where you count | Law's count before any fix | fix needed |
|---|---|---|
| after the join, `COUNT(s.student_id)` | 0 | none |
| before the join, in a CTE | `NULL` (no CTE row for Law) | `COALESCE(count, 0)` |
