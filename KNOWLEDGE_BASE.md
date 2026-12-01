# Knowledge Base

Interview learnings collected from solved problems.

## PANDAS

### merge(validate=) guards against silent fan-out
- **Learning:** `validate` asserts the key relationship; on duplicate keys it raises `MergeError` instead of silently multiplying rows. It never changes the result, it only stops a bad merge.
- **Values:** `'1:1'` keys unique on both sides · `'1:m'` unique on left · `'m:1'` unique on right (fact -> dimension lookup) · `'m:m'` no check (default).
- **Example:** `agg.merge(library_books, on='book_id', validate='one_to_one')` -> `MergeError: Merge keys are not unique in right dataset; not a one-to-one merge`
- **SQL equivalent:** none inside the join; a PK/UNIQUE constraint on the table is the closest guard.
- **Source:** LeetCode 3570 (1 Dec 2026)
