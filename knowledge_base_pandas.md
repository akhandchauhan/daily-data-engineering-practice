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

### 2. Left join + fillna to re-add rows a filter dropped
_LeetCode 1251_

In 1251 the `where`-style filter `df[purchase_date.between(start, end)]` keeps only sales that land inside a price window. A product with no qualifying sale (or no sale at all) has no surviving row, so after the groupby `g` is missing that product_id. But the spec wants those products back with `average_price = 0`.

So you left-join a second time, onto the full product list. Every product has at least one price row, so `prices['product_id']` is the complete key list. Left join keeps all of them; the missing ones come back `NaN`, and `fillna(0)` sets them to 0.

```python
df = merged[merged['purchase_date'].between(merged['start_date'], merged['end_date'])]
g  = df.groupby('product_id')...          # only products with a qualifying sale

out = prices[['product_id']].drop_duplicates().merge(g, how='left', on='product_id')
out['average_price'] = out['average_price'].fillna(0)   # unsold product -> 0
```

| product | in `g`? | after left join | after fillna |
|---|---|---|---|
| 1, 2 (sold) | yes | real price | unchanged |
| 3 (no sale) | no | `NaN` | `0` |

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
