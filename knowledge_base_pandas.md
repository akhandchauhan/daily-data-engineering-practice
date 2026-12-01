# Pandas Knowledge Base

Short interview learnings from solved problems. One idea each, plain language.

## MERGE

_LeetCode 3570_

### validate= catches bad joins early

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
