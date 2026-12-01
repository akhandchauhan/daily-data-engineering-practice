# Pandas Knowledge Base

Short interview learnings from solved problems. One idea each, plain language.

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

### 4. Left join + fillna to keep rows with no match
_LeetCode 1251_

An inner join (or a filter after merge) drops keys that had no match. To keep every key, left-merge the aggregate onto the full key list, then `fillna` the gap.

Full keys `[1, 2, 3]`, aggregate only has 1 and 2:

| step | result |
|---|---|
| `all_ids.merge(agg, how='left', on='product_id')` | 3's `average_price` is `NaN` |
| `.fillna(0)` | 3's `average_price` becomes `0` |

```python
out = all_ids.merge(agg, how='left', on='product_id')
out['average_price'] = out['average_price'].fillna(0)
```

## LOC

### 2. .loc with a lambda filters inside a chain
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

### 3. isin() for filtering, never `in`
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
