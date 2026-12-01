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

**Rule.** When a filter or inner join can drop an entity you still have to report, rebuild the output from the complete key list with a left join, then `fillna` the gaps. Reach for this any time the spec says "include X even when it has no data".

**Why 1251 needs it.** The task requires every product in the result, and a product with no sales must show `average_price = 0`. The natural pipeline silently deletes such products, so you restore them at the end.

**Where the row is lost, and where it returns.** Product 3 has a price but was never sold:

```
prices + sales  --filter-->  groupby g  --rebuild-->  fillna
   3 present      3 dropped    3 absent    3 = NaN      3 = 0
```

1. **Filter.** `df[purchase_date.between(start, end)]` keeps a sale only when its date falls inside that price window. Product 3 has no sale, so no row survives. Note the first merge being `how='left'` does not protect it: the left join gives product 3 one row with `purchase_date = NaT`, and `NaT.between(...)` is `False`, so the filter removes it regardless. An inner merge there would behave the same.
2. **Groupby.** `g` holds only products with a surviving sale, so 1 and 2. Product 3 is gone.
3. **Rebuild (the key decision).** The restored list must contain every product. `prices` has a row per product and the sales do not, so the complete list comes from `prices`, never from the sales side. Left-join `g` onto it: all products stay, and product 3, having no match, gets `average_price = NaN`.
4. **fillna.** Convert that `NaN` to `0`.

```python
df = merged[merged['purchase_date'].between(merged['start_date'], merged['end_date'])]
g  = df.groupby('product_id')...                 # products with a surviving sale only

out = prices[['product_id']].drop_duplicates().merge(g, how='left', on='product_id')
out['average_price'] = out['average_price'].fillna(0)   # product 3 (unsold) -> 0
```

| product | in `g`? | after left join | after fillna |
|---|---|---|---|
| 1, 2 (sold) | yes | real price | unchanged |
| 3 (no sale) | no | `NaN` | `0` |

**Alternative.** `g['average_price'].reindex(prices['product_id'].unique(), fill_value=0)` does the rebuild and the fill in one call, replacing the second merge and the `fillna`. It is denser to read but shorter.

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
