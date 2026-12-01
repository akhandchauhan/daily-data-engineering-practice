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

`HAVING` filters groups, so it only sees one value per group: the `GROUP BY` keys and aggregates. A bare column that is not grouped has many values inside a group, so there is nothing to test, and MySQL errors.

| in `HAVING` | in `GROUP BY`? | result |
|---|---|---|
| aggregate, `HAVING SUM(v) > 15` | not needed | works (the normal use) |
| grouped column, `HAVING g > 1` | yes | works |
| bare column, `HAVING other > 50` | no | `ERROR 1054 Unknown column 'other' in 'having clause'` |

So a column only has to be in `GROUP BY` when you use it **bare**. Wrap it in an aggregate and it needs no `GROUP BY`, that is the whole point of `HAVING`.

Caveat: MySQL resolves a `HAVING` name against `SELECT` aliases first, then grouped columns. If the bare column is also in the `SELECT` list, `HAVING` may match that alias instead of erroring (a MySQL extension, not standard SQL).
