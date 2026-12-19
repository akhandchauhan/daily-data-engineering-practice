# Pandas Knowledge Base

Short interview learnings from solved problems. One idea each, plain language.

**Always think through every condition and chain step as an intermediate result.** For each filter, merge, groupby or assign, write down the frame it produces and check which rows survive before trusting the final output.

**Always convert date columns to timestamps first** with `pd.to_datetime(df['col'])`. Strings cannot do date math or use `.dt`.

## MERGE

### 1. validate= catches bad joins early
_LeetCode 3570_

`validate` checks the key relationship and throws `MergeError` if it's wrong, instead of quietly duplicating rows. It never changes a correct result, it's just a safety check.

| validate | short | keys must be unique in |
|---|---|---|
| `'one_to_one'` | `'1:1'` | both sides |
| `'one_to_many'` | `'1:m'` | left only |
| `'many_to_one'` | `'m:1'` | right only (usual fact to lookup) |
| `'many_to_many'` | `'m:m'` | nothing (the default, how duplicates sneak in) |

```python
agg.merge(books, on='book_id', validate='m:1')   # errors if a book_id repeats in books
```

### 2. Left join + fillna to re-add rows a filter dropped
_LeetCode 1251_

**The problem.** A filter can quietly remove whole products. The question says a product with no sales still belongs in the answer, with `average_price = 0`. So after you filter, you have to put those products back.

**Follow one product through the pipeline.** Product 3 has a price but was never sold:

```
prices+sales   --between filter-->   groupby g   --rebuild-->   fillna
  3 present          3 dropped        3 absent     3 = NaN       3 = 0
```

1. **Filter** = `df[purchase_date.between(start, end)]`. Keeps a sale only if its date sits inside that price's window. Product 3 has no sale, so no row survives. (Making the first merge `how='left'` does not save it: the left join gives product 3 one row with `purchase_date = NaT`, and `NaT.between(...)` is `False`, so the filter drops it anyway.)
2. **Groupby** = `df.groupby('product_id')`. Leaves only products that had a matching sale, so 1 and 2. Product 3 is gone.
3. **Rebuild** = the complete product list. Take it from `prices`, not from the sales, because `prices` has a row for every product while the sales do not. Left-join `g` onto that list so every product stays; product 3 has no match, so its `average_price` comes back `NaN`.
4. **fillna** = `NaN -> 0`. Product 3's `average_price` becomes `0`.

```python
df = merged[merged['purchase_date'].between(merged['start_date'], merged['end_date'])]
g  = df.groupby('product_id')...                 # only products with a matching sale

out = prices[['product_id']].drop_duplicates().merge(g, how='left', on='product_id')
out['average_price'] = out['average_price'].fillna(0)   # product 3 (unsold) -> 0
```

| product | in `g`? | after left join | after fillna |
|---|---|---|---|
| 1, 2 (sold) | yes | real price | unchanged |
| 3 (no sale) | no | `NaN` | `0` |

**The reusable rule:** whenever a filter or inner join can drop an entity you still need, rebuild from the complete key list with a left join, then `fillna`.

## LOC

### 3. .loc with a lambda filters inside a chain
_LeetCode 577_

`.loc` keeps the rows where a mask is True. If you write the mask as a lambda, pandas passes the current dataframe into it as `d`, so you can filter right after a merge without saving that dataframe to a variable first.

| form | does |
|---|---|
| `.loc[mask]` | filter rows |
| `.loc[mask, cols]` | filter rows and pick columns, one step |
| `.loc[lambda d: mask]` | mask built from the current frame (chain friendly) |

Sample `df`:

```python
   name   bonus
   Brad    NaN
   John    NaN
    Dan    500
 Thomas   2000
```

| expression | returns |
|---|---|
| `df.loc[df['bonus'] < 1000]` | the Dan row (name and bonus) |
| `df.loc[df['bonus'] < 1000, ['name']]` | just the name column for Dan |
| `df.loc[lambda d: d['bonus'].isna()]` | the Brad and John rows |

Gotcha: combine conditions with `&` / `|` and wrap each one in parentheses. `&` and `|` bind tighter than `<`, `==`, so an unwrapped `d['bonus'] < 1000 | ...` is parsed wrong.

```python
(employee.merge(bonus, how='left', on='empId')
    .loc[lambda d: (d['bonus'].isna()) | (d['bonus'] < 1000), ['name', 'bonus']])
```

## MEMBERSHIP

### 4. isin() for filtering, never `in`
_general_

Use `.isin()` to filter: it checks each value and returns a True/False per row. The `in` operator returns one bool, and on a Series it checks the **index labels, not the values**, so it quietly gives wrong answers.

```python
s = pd.Series([10, 20, 30])   # index 0,1,2
20 in s        # False  <- 20 is a value, not an index label
2 in s         # True   <- 2 IS an index label
s.isin([20, 30])   # 0:False 1:True 2:True  <- what you actually want
```

- `.isin()` takes a list / set / Series; negate the whole mask with `~df['x'].isin([...])`.
- `in` is only right for label checks like `'bonus' in df.columns`.

## WINDOW_FUNCTION

### 5. Anchor on a real row, don't lean on NaN to filter
_LeetCode 3580_

When `shift` (or `LEAD`/`LAG`) runs off the edge of a group, it leaves `NaN`. A filter like `rating > next_rating` then drops those edge rows on its own, because a comparison with `NaN` is `False`. It works, but the reader cannot see which row you meant to keep. Add an explicit anchor so the intent is on the page.

```python
# keep each employee's newest row (rnk == 1), then test the 3-review run on it
d = d[(d['rnk'] == 1) & (d['rating'] > d['second']) & (d['second'] > d['third'])]
```

### 12. ffill() is the one-line forward fill; groupby-first is the by-hand version
_LeetCode 2388_

`ffill()` copies the last non-null value down. To rebuild it with groupby, a running count of non-nulls gives each NaN the group id of the last real value, and `transform('first')` fills the group. `first` skips NaN, so no placeholder is needed.

```python
df['drink'] = df['drink'].ffill()
# by hand
g = df['drink'].notna().cumsum()
df['drink'] = df.groupby(g)['drink'].transform('first')
```

### 13. max/min on a string column with NaN raises TypeError
_LeetCode 2388_

`groupby(...).transform('max')` on a string column that contains NaN fails with `TypeError: agg function failed`, because Python can't order a string against a float. Prefer `first`, which skips NaN. If you fill with `''` first, an all-NaN group comes back as `''`, not NaN.

```python
df.groupby('g')['drink'].transform('max')    # TypeError when NaN is present
df.groupby('g')['drink'].transform('first')  # works, skips NaN
```

## DTYPES

### 6. Cast back to int after a shift/NaN step
_LeetCode 3580_

`shift` introduces `NaN`, which turns the whole column `float64`. A later subtraction stays float, so the answer prints `3.0` instead of `3`. Once the `NaN` rows are filtered out, cast back to `int`.

```python
out['improvement_score'] = (out['rating'] - out['third']).astype(int)
```

### 11. round() is round-half-to-even, so it can differ from SQL ROUND
_LeetCode 3808_

pandas `round` (same as `numpy.round` and Python `round`) rounds an exact halfway value to the nearest **even** digit ("banker's rounding"), so `0.625` becomes `0.62`. MySQL `ROUND` on an exact DECIMAL rounds half **up**, so `5/8` becomes `0.63`. The expected answer usually follows the SQL rule. Fix by nudging the value with a tiny epsilon before rounding, or by doing exact integer math.

Value `5/8 = 0.625` (exactly representable in binary, so it is a true tie):

| expression | result |
|---|---|
| MySQL `ROUND(5/8, 2)` (DECIMAL) | 0.63 |
| MySQL `ROUND(0.625E0, 2)` (DOUBLE) | 0.62 |
| pandas `(5/8)` `.round(2)` | **0.62** |
| pandas `(5/8 + 1e-9).round(2)` | 0.63 |
| `0.875` `.round(2)` (tie, but the even digit is 8) | 0.88 (same as half up) |

Only ties where the lower digit is already even look "right". Checked fractions `k/n` with `n` from 5 to 300 and `k/n >= 0.6`: plain `round(2)` disagreed with half-up for 74 of them (for example 5/8, 25/40, 29/40), and adding `1e-9` fixed all 74.

```python
.assign(ratio=lambda d: (d['cnt'] / d['total'] + 1e-9).round(2))      # half-up, simple
# exact alternative with integers (hundredths, half up): (200*cnt + total) // (2*total) / 100
```

Related: compare a threshold with integers, not floats: `cnt * 10 >= total * 6` instead of `cnt / total >= 0.6`. (For `n` up to 300 the float comparison happened to agree, but integers cannot drift.)

### 15. round() with a dict rounds only the listed columns
_LeetCode 3230_

`df.round(2)` rounds every float column. `df.round({'col': n})` rounds just the columns you name, each to its own precision, and leaves the rest alone. Use it on the final result: `sum()` / `mean()` of float money columns carry noise (`4.029999999999999`), and this cleans only the output columns. A misspelled key is ignored silently, and a text column in the dict is skipped without an error, so check the printed output. It does not change the tie rule, see entry 11.

```python
.round({'total_amount': 2, 'avg_transaction_amount': 2})
#    total_amount  avg_transaction_amount
# 0          4.03                    2.01     (raw: 4.029999999999999, 2.0149999999999997)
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

After a left merge, a group with no matches holds only NaN. pandas `sum()` still returns `0` for it, so you do not need `fillna(0)` before or after. The column does become `float64`, so cast back to `int`. Use `min_count=1` if you want NaN instead.

| expression | returns |
|---|---|
| `pd.Series([np.nan]).sum()` | 0.0 |
| `pd.Series([np.nan]).sum(min_count=1)` | NaN |

```python
.groupby(['salesperson_id', 'name'], as_index=False)
.agg(total=('price', 'sum'))     # Jerry -> 0.0, no fillna needed
.astype({'total': int})          # float64 -> int
```

This differs from SQL, where `SUM` on no rows returns NULL (SQL KB entry 4).

### 8. nunique on the key, not on a date column
_LeetCode 1132_

`nunique` counts distinct values of the column you point it at. To count posts, use `post_id`. `remove_date` counts distinct dates, so two posts removed on the same day count once. `nunique` of the grouping column inside `groupby` is always 1.

Data: spam posts 2, 4, 7 reported on 07-04. Posts 2 and 7 were removed on 07-20.

| expression | value |
|---|---|
| `('post_id','nunique')` | 3 |
| `('remove_date','nunique')` | **1** (2 posts were removed) |
| `('action_date','nunique')` | **1** (grouping column) |

```python
.assign(removed=lambda d: d['post_id'].where(d['remove_date'].notna()))
.agg(total=('post_id','nunique'), removed=('removed','nunique'))
```

### 16. groupby drops NaN keys, SQL GROUP BY keeps NULL
_LeetCode 1050_

pandas `groupby` drops rows with NaN in the key columns by default. SQL `GROUP BY` keeps NULL as its own group. Pass `dropna=False` to get SQL behavior. Ran on a 3-row NaN group: pandas dropped `(NaN, 5)`, SQL returned `NULL 5`.

```python
df.groupby(['actor_id', 'director_id'], dropna=False).size()
```

### 17. Three ways to count rows per group
_LeetCode 1050_

| Form | Returns | Use when |
|---|---|---|
| `groupby(k, as_index=False).size()` | one row per group, count in `size` column | you want the group table |
| `df.value_counts(k)` | Series, sorted by count descending | quick counts, then `.reset_index()` |
| `groupby(k)[col].transform('size')` | one value per original row | you need to keep every row |

## DATE_TIME

### 9. strftime vs to_period for a month column
_LeetCode 1843_

Both turn a date into "its month", but they return different types. `strftime('%Y-%m-01')` returns a **string**, so it only labels the month. `to_period('M')` returns a **month period**, so pandas knows it is a month and you can do math on it.

Use `strftime` when you only group, sort or display. Use `to_period('M')` when you need "the next month" or "the gap between months", for example consecutive months.

Sample value `2021-12-10 10:00:00`:

| | `dt.strftime('%Y-%m-01')` | `dt.to_period('M')` |
|---|---|---|
| returns | `'2021-12-01'` | `2021-12` |
| dtype | `object` (string) | `period[M]` |
| group / sort / `<` compare | works | works |
| `month + 1` | not defined (a string) | `2022-01` (year rolls over) |
| `month - month` | `TypeError` | works, a month offset |
| back to a date | `pd.to_datetime(month)` | `month.dt.to_timestamp()` gives `2021-12-01` |

```python
.assign(month=lambda d: d['day'].dt.to_period('M'))     # keep it as a period
...
.loc[lambda d: d['month'] + 1 == d['next_month']]       # consecutive months, even Dec -> Jan
```

**Rule:** a string cannot do month math, a period can. If you picked `strftime` and then need to compare months, switch to `to_period('M')`.

### 10. Islands over rows miss gaps where a month has no row
_LeetCode 1843_

The "changed value then `cumsum`" islands trick groups **adjacent rows**. If a month has no row at all, the months on either side become adjacent and look consecutive. Check the actual month gap, or fill in the missing months first.

| months with rows | over limit | adjacent rows | islands says | truth |
|---|---|---|---|---|
| Jan, Mar (no Feb row) | both | yes | 2 in a row | **not consecutive** |
| Jan, Feb | both | yes | 2 in a row | consecutive |

```python
# after filtering to over-limit months and shifting within the account:
.loc[lambda d: d['month'] + 1 == d['next_month']]   # real gap check, rows alone are not enough
```

## WHERE

### 14. Build a one-row DataFrame from a scalar: wrap it in a list or pass index
_LeetCode 2082_

A dict of only scalars has no length, so pandas cannot tell how many rows to build and raises `ValueError`. `{'rich_count': [cnt]}` gives the column a length of 1. Passing `index=[0]` does the same for a bare scalar. `nunique()` / `count()` return a scalar, so this comes up every time you wrap an aggregate into a result table.

| form | result |
|---|---|
| `pd.DataFrame({'rich_count': cnt})` | `ValueError: If using all scalar values, you must pass an index` |
| `pd.DataFrame({'rich_count': [cnt]})` | 1 row, index 0 |
| `pd.DataFrame({'rich_count': cnt}, index=[0])` | 1 row, index 0 |
| `pd.DataFrame([{'rich_count': cnt}])` | 1 row, index 0 |
| `pd.DataFrame({'rich_count': cnt}, index=['a','b','c'])` | 3 rows, scalar repeated |

```python
cnt = df.query('amount > 500')['customer_id'].nunique()   # scalar: 2
pd.DataFrame({'rich_count': [cnt]})
#    rich_count
# 0           2
```

Name the column exactly as the expected output (`rich_count`), or the answer is wrong even with the right number.

### 19. where(cond) keeps values where True, NaN where False
_LeetCode 1211_

`where` keeps the value where the condition is True and puts NaN where it is False. That makes `where` plus `count` a "count only the rows that match" filter, because `count` skips NaN. Call it on one column, and it takes only `(cond, other)`.

```python
d['rating'].where(d['rating'] < 3)      # [NaN, 1, 2]  for ratings [5, 1, 2]
d['rating'].where(d['rating'] < 3, 0)   # [0, 1, 2]    other replaces the False rows
```
