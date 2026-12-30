# Pandas Knowledge Base

Short interview learnings from solved problems. One idea each, plain language.

**Always think through every condition and chain step as an intermediate result.** For each filter, merge, groupby or assign, write down the frame it produces and check which rows survive before trusting the final output.

**Always convert date columns to timestamps first** with `pd.to_datetime(df['col'])`. Strings cannot do date math or use `.dt`.

## MERGE

### 1. validate= catches bad joins early
_LeetCode 3570_

`validate` raises `MergeError` if the key relationship is wrong, instead of quietly duplicating rows. It never changes a correct result.

| validate | short | keys must be unique in |
|---|---|---|
| `'one_to_one'` | `'1:1'` | both sides |
| `'one_to_many'` | `'1:m'` | left only |
| `'many_to_one'` | `'m:1'` | right only (usual fact to lookup) |
| `'many_to_many'` | `'m:m'` | nothing (the default, how duplicates sneak in) |

```python
agg.merge(books, on='book_id', validate='m:1')
```

### 2. Left join + fillna to re-add rows a filter dropped
_LeetCode 1251_

A filter or inner join can drop an entity you still need (a product with no sales must show `0`). Rebuild from the complete key list (`prices`, not the sales), left join the result onto it, then `fillna`. A `how='left'` merge before the filter does not help: `NaT.between(...)` is `False`, so the filter drops that row anyway.

```python
g   = df.groupby('product_id')...                       # only products with a sale
out = prices[['product_id']].drop_duplicates().merge(g, how='left', on='product_id')
out['average_price'] = out['average_price'].fillna(0)   # unsold product -> 0
```

### 24. After a merge, a clashing column gets `_x` (left table) and `_y` (right table)
_LeetCode 185_

If both tables have a column with the same name and it is not the join key, pandas keeps both and adds `_x` for the left table and `_y` for the right. A key with the same name on both sides (`on='id'`) is merged into one column and gets no suffix. With `left_on` and `right_on` the keys are different names, so each is kept, but a shared name like `id` still gets suffixes. Which table is left decides which side is `_x`, so use `suffixes=` to avoid guessing.

```python
employee.merge(department, left_on='departmentId', right_on='id')
# columns: id_x, name_x, salary, departmentId, id_y, name_y
#          name_x = employee name, name_y = department name
employee.merge(department, left_on='departmentId', right_on='id', suffixes=('_employee', '_department'))
```

### 25. `df['col'].sum()` is a number, `df[['col']].sum()` is a Series
_LeetCode 585_

One bracket picks a Series, so `.sum()` returns a plain number. Double brackets pick a DataFrame, so `.sum()` returns a Series indexed by column name. Wrapping that Series in `[ ]` puts the whole Series inside the cell. To get a one-row frame from the Series, use `.to_frame().T`.

```python
s = df['tiv_2016'].sum()             # 75
pd.DataFrame({'tiv_2016': [s]})      # one row, one column

t = df[['tiv_2016']].sum()           # Series, index = 'tiv_2016'
t.to_frame().T                       # one row, one column
```

## LOC

### 3. .loc with a lambda filters inside a chain
_LeetCode 577_

A lambda in `.loc` receives the current frame as `d`, so you can filter right after a merge without saving it to a variable. Combine conditions with `&` / `|` and wrap each one in parentheses.

```python
(employee.merge(bonus, how='left', on='empId')
    .loc[lambda d: (d['bonus'].isna()) | (d['bonus'] < 1000), ['name', 'bonus']])
```

### 27. `df['col']` is a Series, `df[['col']]` is a DataFrame
_LeetCode 177_

The outer `[]` selects from the table, the inner `[]` is a list of column names. Use `[]` when the next step needs a column of values (a dict value in `pd.DataFrame`, `.max()`), and `[[]]` when it needs a table. A whole table cannot be a dict value.

| You write | You get |
|---|---|
| `df['salary']` | Series, just the values (1D) |
| `df[['salary']]` | DataFrame, a table with a header (2D) |

```python
pd.DataFrame({'new_name': df['salary']})             # column -> new table
df[['salary']].rename(columns={'salary': 'new_name'})  # already a table -> rename
```

## MEMBERSHIP

### 4. isin() for filtering, never `in`
_general_

`in` returns one bool and on a Series checks the **index labels, not the values**. `.isin()` checks each value. Negate with `~`.

```python
s = pd.Series([10, 20, 30])
20 in s            # False  (20 is a value, not an index label)
s.isin([20, 30])   # False, True, True
```

## WINDOW_FUNCTION

### 5. Anchor on a real row, don't lean on NaN to filter
_LeetCode 3580_

When `shift` runs off a group's edge it leaves `NaN`, and `NaN > x` is `False`, so those rows drop out by accident. Add an explicit anchor so the intent is visible.

```python
d = d[(d['rnk'] == 1) & (d['rating'] > d['second']) & (d['second'] > d['third'])]
```

### 12. ffill() is the one-line forward fill
_LeetCode 2388_

`ffill()` copies the last non-null value down. By hand: a running count of non-nulls is the group id, and `transform('first')` fills the group (`first` skips NaN).

```python
df['drink'] = df['drink'].ffill()
# by hand
g = df['drink'].notna().cumsum()
df['drink'] = df.groupby(g)['drink'].transform('first')
```

### 13. max/min on a string column with NaN raises TypeError
_LeetCode 2388_

Python cannot order a string against a float, so `transform('max')` fails on strings with NaN. Use `first`, which skips NaN.

```python
df.groupby('g')['drink'].transform('max')    # TypeError when NaN is present
df.groupby('g')['drink'].transform('first')  # works
```

### 21. rolling(): moving sum or average over a sliding window
_LeetCode 1321_

`rolling(n)` looks at the current row plus the `n-1` rows before it, and you must add an aggregation (`.sum()`, `.mean()`, ...). The first `n-1` rows have no full window, so they are `NaN`. A window like `'7D'` counts days, not rows, so a missing date does not stretch it. It needs a datetime index or `on='col'`.

Data: `amt` = 10, 20, 30, 40 on days Jan 1, Jan 2, Jan 3, Jan 6 (Jan 4 and 5 missing).

| expression | result | note |
|---|---|---|
| `rolling(3).sum()` | NaN, NaN, 60, 90 | last 3 rows, first 2 are NaN |
| `rolling(3, min_periods=1).sum()` | 10, 30, 60, 90 | keeps the partial windows |
| `rolling('3D', on='day').sum()` | 10, 30, 60, **40** | last 3 days, Jan 6 only sees itself |
| `rolling(3, center=True).sum()` | NaN, 60, 90, NaN | window centered on the row |

```python
d['amt'].rolling(7).sum()                          # last 7 rows
d.rolling('7D', on='visited_on')['amount'].sum()   # last 7 days
```

Sort by the date first. For a row-based 7-day average where every day has a row, `rolling(7).mean()` then drop the first 6 rows with `.dropna()`.

### 22. rank(method=...) picks how ties are numbered
_LeetCode 178_

`rank()` returns floats, so cast with `.astype(int)`. Each method matches a SQL window function:
- `method='min'` is `RANK` (gaps after a tie).
- `method='dense'` is `DENSE_RANK` (no gaps).
- `method='first'` is `ROW_NUMBER` (ties numbered in row order).

```python
df['rank'] = df['score'].rank(method='dense', ascending=False).astype(int)

# ROW_NUMBER() OVER (PARTITION BY g ORDER BY x DESC), two ways
df.groupby('g')['x'].rank(method='first', ascending=False).astype(int)
df.sort_values('x', ascending=False).groupby('g').cumcount() + 1
```

| score | min | dense | first |
|---|---|---|---|
| 4 | 1 | 1 | 1 |
| 4 | 1 | 1 | 2 |
| 3 | 3 | 2 | 3 |
| 3 | 3 | 2 | 4 |
| 2 | 5 | 3 | 5 |

## DTYPES

### 6. Cast back to int after a shift/NaN step
_LeetCode 3580_

`shift` adds `NaN`, which makes the column `float64`, so the answer prints `3.0`. Once the NaN rows are filtered out, cast back.

```python
out['improvement_score'] = (out['rating'] - out['third']).astype(int)
```

### 11. round() is round-half-to-even, so it can differ from SQL ROUND
_LeetCode 3808_

pandas `round` rounds an exact tie to the nearest even digit, so `0.625` becomes `0.62`. MySQL `ROUND` on a DECIMAL rounds half up (`0.63`), and the expected answer usually follows SQL. Nudge by a tiny epsilon, or use integer math. Compare thresholds with integers too (`cnt * 10 >= total * 6`, not `cnt / total >= 0.6`).

| expression | result |
|---|---|
| MySQL `ROUND(5/8, 2)` | 0.63 |
| pandas `(5/8).round(2)` | **0.62** |
| pandas `(5/8 + 1e-9).round(2)` | 0.63 |

```python
.assign(ratio=lambda d: (d['cnt'] / d['total'] + 1e-9).round(2))
```

### 15. round() with a dict rounds only the listed columns
_LeetCode 3230_

`df.round({'col': n})` rounds just the named columns, each to its own precision, which cleans float noise like `4.029999999999999` in the output. A misspelled key is ignored silently, so check the printed result.

```python
.round({'total_amount': 2, 'avg_transaction_amount': 2})
```

### 18. int / int in pandas gives a float
_LeetCode 1211_

`/` always returns a float, even when the result is whole (`6/3` is `2.0`). For whole-number division use `//`.

```python
5 / 2    # 2.5
6 / 3    # 2.0
5 // 2   # 2
```

## GROUPBY

### 7. sum() of an all-NaN group is 0, not NaN
_LeetCode 2372_

After a left merge, a group with no matches sums to `0`, so no `fillna(0)` is needed (the column becomes `float64`, so cast back to `int`). Use `min_count=1` to get NaN instead. SQL `SUM` on no rows returns NULL, so this differs.

```python
.agg(total=('price', 'sum'))     # Jerry -> 0.0
.astype({'total': int})
```

### 8. nunique on the key, not on a date column
_LeetCode 1132_

`nunique` counts distinct values of the column you point at. To count posts use `post_id`: `remove_date` counts days (two posts removed the same day count once), and the grouping column is always 1.

```python
.assign(removed=lambda d: d['post_id'].where(d['remove_date'].notna()))
.agg(total=('post_id', 'nunique'), removed=('removed', 'nunique'))
```

### 16. groupby drops NaN keys, SQL GROUP BY keeps NULL
_LeetCode 1050_

pandas drops rows with NaN in the key columns by default. Pass `dropna=False` to match SQL.

```python
df.groupby(['actor_id', 'director_id'], dropna=False).size()
```

### 17. Three ways to count rows per group
_LeetCode 1050_

| Form | Returns | Use when |
|---|---|---|
| `groupby(k, as_index=False).size()` | one row per group, count in `size` | you want the group table |
| `df.value_counts(k)` | Series, sorted descending | quick counts, then `.reset_index()` |
| `groupby(k)[col].transform('size')` | one value per original row | you need to keep every row |

Inside `.agg`, `size` still needs a column: `cnt=('rating', 'size')` is `COUNT(*)`, `('rating', 'count')` is `COUNT(rating)` (skips NaN).

### 26. Take the max of the group totals, not of the raw rows
_LeetCode 2324_

`transform('sum')` puts each group's total on its rows, so the next `max` must run on that total column. Running it on the raw values compares a total with a single row.

```python
df['total'] = df.groupby(['user_id', 'product_id'])['tot'].transform('sum')
df.groupby('user_id')['tot'].transform('max')     # wrong: largest single row (50)
df.groupby('user_id')['total'].transform('max')   # right: largest total (100)
```

## DATE_TIME

### 9. strftime vs to_period for a month column
_LeetCode 1843_

`strftime('%Y-%m-01')` returns a **string**: fine for group, sort and display, but no month math. `to_period('M')` returns a **period**: `month + 1` rolls the year over (Dec + 1 is Jan).

```python
.assign(month=lambda d: d['day'].dt.to_period('M'))
.loc[lambda d: d['month'] + 1 == d['next_month']]    # consecutive months, even Dec -> Jan
```

### 10. Islands over rows miss gaps where a month has no row
_LeetCode 1843_

The "changed value then `cumsum`" islands trick groups **adjacent rows**. If a month has no row (Jan, Mar), the months on either side look consecutive. Check the real month gap, or fill in the missing months first.

```python
.loc[lambda d: d['month'] + 1 == d['next_month']]    # real gap check, rows alone are not enough
```

### 20. .dt accessor vs import datetime as dt
_general_

`.dt` is a pandas accessor that reads date parts from a whole `datetime64` column at once. It has nothing to do with `import datetime as dt`, which handles one date object at a time (and needs a slow `apply` on a column). Cast first with `pd.to_datetime`, or `.dt` errors on strings.

```python
df['date']  = pd.to_datetime(df['date'])
df['year']  = df['date'].dt.year          # also .month .day .quarter .weekday
df['dname'] = df['date'].dt.day_name()    # "Monday"
```

## WHERE

### 14. Build a one-row DataFrame from a scalar: wrap it in a list
_LeetCode 2082_

A dict of only scalars has no length and raises `ValueError`. Wrap the scalar in a list (or pass `index=[0]`). Name the column exactly as the expected output.

```python
cnt = df.query('amount > 500')['customer_id'].nunique()
pd.DataFrame({'rich_count': [cnt]})
```

### 19. where(cond) keeps values where True, NaN where False
_LeetCode 1211_

`where` plus `count` counts only the matching rows, because `count` skips NaN. Call it on one column, and it takes only `(cond, other)`.

```python
d['rating'].where(d['rating'] < 3)      # [NaN, 1, 2]  for ratings [5, 1, 2]
d['rating'].where(d['rating'] < 3, 0)   # [0, 1, 2]    other replaces the False rows
```

### 23. `.empty` returns the NULL row when a filter finds nothing
_LeetCode 176_

A filtered DataFrame with no matches has zero rows, the same as an empty SQL result. When the answer must be NULL, check `.empty` and return a one-row frame holding `None`.

```python
if result.empty:
    return pd.DataFrame({'SecondHighestSalary': [None]})
```

## UNION

### 28. UNION ALL is `pd.concat`, UNION is `concat` + `drop_duplicates`

`concat` stacks rows and keeps duplicates, like `UNION ALL`. Add `drop_duplicates()` to get `UNION`. Unlike SQL, columns are matched by name, not position, so a differently named column becomes a new NaN-filled column.

```python
pd.concat([a, b], ignore_index=True)                   # UNION ALL
pd.concat([a, b], ignore_index=True).drop_duplicates() # UNION
```

`ignore_index=True` gives a clean 0..n index. `drop_duplicates` treats two NaN values as equal, like `UNION` does with NULLs.
