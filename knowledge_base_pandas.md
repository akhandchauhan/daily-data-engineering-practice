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
