# SQL Knowledge Base

Short interview learnings from solved problems. One idea each, plain language.

## DATE_TIME

### 1. MONTH() over MONTHNAME() for month logic

`MONTHNAME()` returns a locale-dependent string (set by `lc_time_names`), so string matches break on a non-English server. `MONTH()` returns 1 to 12, which is locale-proof.

```sql
CASE WHEN MONTH(sale_date) IN (12, 1, 2) THEN 'Winter' ... END
```
_LeetCode 3564_
