# Pandas Knowledge Base

Short interview learnings from solved problems. One idea each, plain language.

## MERGE

### validate= — catch bad joins early
`validate` checks the key relationship and throws `MergeError` if it's wrong, instead of quietly duplicating rows. It never changes a correct result — it's just a safety check.

- `'1:1'` — key unique on both sides
- `'m:1'` — key unique on the right (normal fact → lookup table)
- `'1:m'` — key unique on the left
- default — no check (how duplicates sneak in)

```python
agg.merge(books, on='book_id', validate='m:1')   # errors if a book_id repeats in books
```
_LeetCode 3570_
