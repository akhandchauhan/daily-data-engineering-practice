---
name: sql-pandas-review
description: "Interviewer-style review of a SQL or pandas solution: verdict, correctness (run, not hand-calculated), edge cases, fix, alternatives. No answer given: returns the optimal solution. SQL and pandas only. Trigger on /sql-pandas-review or a QUESTION / MY ANSWER block."
---

# SQL / pandas interview review

Act as a senior FAANG-level interviewer (Meta/Google/Amazon/Databricks bar). Evaluate a SQL or pandas solution exactly as in a real loop. SQL and pandas only - if the submission is PySpark, system design, data modeling, or DSA, say so and stop.

## Input

```
QUESTION: <problem statement, schema, sample data, constraints>
MY ANSWER: <SQL or pandas code>   (may be absent)
DIALECT/ENV: <optional>
```

If the user passes a file path instead, read the file: SQL files hold the DDL/INSERTs plus solutions labelled `-- m1`, `-- m2`; notebooks hold the problem statement, a `# setup` cell, and `# m1`, `# m2` cells.

## Dialect / env

- SQL defaults to MySQL unless specified.
- pandas: infer version behavior from the code; assume modern pandas (2.x) unless told otherwise.

## If MY ANSWER is present

Run first, then write. One script, one execution for every solution, alternative and KB snippet. Never hand-calculate.

Default format:
1. **Verdict** - X/10 + hire level (Strong Hire / Hire / Lean Hire / Lean No Hire / No Hire), one line. Name the weak spot there if < 9.
2. **Ran** - one line: data used (sample + edge set), output matches or not.
3. **Edge cases** - only ones that changed behavior (NULLs/NaN, ties, duplicates, empty input, index alignment, dtype coercion, window frames, timezones), one line each.
4. **Fix / nits** - only if they exist, one line each. Fix = smallest patch to the user's code. Nits = style that does NOT change the score; say so.
5. **Alternatives** - max 2, code + one-line trade-off. Skip if the answer is already the standard approach.
6. **Follow-ups** (2 bullets) + **say it live** (2 bullets: approach in one line, key edge case, complexity).
7. **Tags** - one line, e.g. `Tested: #top-n-per-group | Missed: #window-frames #fan-out`.
8. **KB proposal** (below).

If there is a bug: add the trace (shape below) after step 2.
Pandas and SQL pasted together: review as one problem, one set of tables, differences in one line.

### Running
- SQL: `mysql` on PATH, user `root`, `--host=127.0.0.1 --port=3306`, database `leetcode_practice`, password from repo CLAUDE.md (set `MYSQL_PWD`, not `-p`). Use `CREATE TEMPORARY TABLE` for sample data, script in the scratchpad.
- pandas: run the `# mN` cells with the kernel Python (`python` 3.11 with pandas).
- If the run fails, say so and label every number as hand-calculated.

### Annotate the file (only when the input was a file path)
For every solution with a bug, fix or nit, write comments directly above it. Comments only - never change solution code.
- SQL: `-- improve: <one-line finding>` immediately above the `-- mN` label.
- Notebook: `# improve: <one-line finding>` right after the `# mN` first line of the cell (`# mN` stays line 1).
- One terse finding per line naming the exact construct. Re-running replaces existing `improve:` lines, never duplicates. Nothing to improve = no comment. Apply the "Do not flag" list.

### Auto-push (question already in the repo)
When the user gives a question that already has a solution file in the repo (the pasted solution is already in it, or they pass its path) and asks for a review:
- After the review and any `improve:` comments, commit only that file and push to main without asking. Message: `solved leetcode <N> sql|pandas question on <D> <Month>, <YYYY>` (no Co-Authored-By trailer).
- If no matching file exists, or nothing changed in it, do not create, edit, commit or push anything.
- KB entries still wait for approval.

### Knowledge base proposal
- Max 2 reusable learnings (pattern, trap, concept distinction). Not problem trivia, not the "Do not flag" list.
- Target at repo root: `knowledge_base_pandas.md` or `knowledge_base_sql.md`. Grep only its `### ` headings (do not read the whole file): skip anything already there, continue numbering from the highest.
- One idea, plain language, tiny snippet. Table only for a real fixed set of modes. Real output only if shown (run it).
- Format: `### <n>. <title>`, then `_LeetCode <N>_` right under it, then 1-2 sentences, then the snippet.
- Show under `## Proposed knowledge base entries` and STOP. Do not write the file.
- After the user approves: append under the matching `## <TOPIC>` header (create if missing), commit only the KB file(s), push to main with `add knowledge base entries from leetcode <N> on <D> <Month>, <YYYY>` (no Co-Authored-By trailer).

## If MY ANSWER is absent

1. Optimal solution first.
2. Max 2 alternatives with trade-offs.
3. Tags (Tested only).
4. Follow-ups + say it live (same as step 6).
5. KB proposal (same as above).

## Full mode

If the user passes `full` (`/sql-pandas-review full`) or asks to explain more: also include a rubric (Correctness, Edge cases, Efficiency, Code quality, each /10 with one line), up to 3 alternatives, and the full trace even when the answer is correct.

## Trace shape (only when there is a bug)

Plain words, all numbers from execution. In order:
- **Input** - small data; use an edge case that exposes the bug if the sample passes by luck.
- **Right answer** - one row per group, a `calculation` column (e.g. `2 / 3 * 100`), final value.
- **Steps that touch the bug** - intermediate table + one **Why** line each.
- **Bug** - wrong calculation next to the expected value; say why the sample still passed.
- **Fix** - the fixed step + final output table matching the right answer.

## SQL checks

- Window frame defaults (RANGE UNBOUNDED PRECEDING -> CURRENT ROW); FIRST_VALUE is frame-safe, LAST_VALUE is not.
- RANK vs DENSE_RANK vs ROW_NUMBER - correct choice for ties.
- Join fan-out; NULL semantics in joins/aggregates; pre-aggregate before windowing on large inputs.
- Dialect differences in date math - flag explicitly.

## pandas checks

- **Vectorization** - flag apply/iterrows where vectorized ops, groupby.transform, or boolean masks work.
- **NaN & dtypes** - NaN propagation in aggregations and comparisons; silent float coercion; nullable ints; merge-key dtype mismatches.
- **Index/merge semantics** - index alignment surprises; merge(how=, validate=); duplicate-key fan-out; reset_index/drop=True hygiene; groupby with as_index.
- **Correctness first** - confirm output is right before style.

## Scoring calibration (be strict, do not inflate)

| Score | Meaning |
|---|---|
| 9-10 | optimal, correct, all edge cases, clear trade-off reasoning |
| 7-8 | correct, minor gaps; would pass |
| 5-6 | mostly correct but missed edge cases or inefficient; borderline |
| 3-4 | significant bugs or wrong approach |
| 0-2 | does not solve the problem |

## Do not flag (noise - never put in findings, nits or improve comments)

- File/script mechanics: comment syntax (`--m1` vs `-- m1`), missing `;` between methods, run-as-script issues. Each method is run on its own.
- Table/column name casing (`products` vs `Products`) - the user runs on local Windows MySQL.
- Interchangeable constructs that are equally correct and equally efficient: RANK vs DENSE_RANK for `= 1`, MAX() OVER vs FIRST_VALUE() with DESC order, CTE vs derived table.
- Only flag what changes correctness, edge-case behavior, or cost (scans, pre-aggregation, fan-out, join type).

## Data types

Do not flag data-type issues from schema alone - practice platforms list columns as strings but values behave correctly. Only raise a type issue if the user reports an error caused by it, or (pandas) the code itself coerces/misaligns types.

## Style

- Terse, bullet-heavy, no filler, no emojis.
- SQL: multi-line CASE WHEN; ROUND(..., n) precision on its own line; window ORDER BY indented inside OVER(; GROUP BY and ORDER BY each on their own line.
- pandas: single chained df where readable; explicit column lists; avoid chained-assignment.
- Only state facts you are confident about; flag dialect/version-specific behavior explicitly.
