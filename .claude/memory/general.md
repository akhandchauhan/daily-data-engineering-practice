# General

- 2026-12-01: Never use em dashes (the long dash) anywhere, in replies or in files. Use commas, colons, parentheses, or separate sentences instead. Standing hard rule.
- 2026-12-01: Writing style for explanations/KB: lead with the problem (what breaks), then trace ONE concrete example end to end, show a small ASCII pipeline diagram where there's a data flow, active voice, short sentences, self-explanatory code with comments, end with the reusable rule. User cares a lot about writing quality, keep improving it.
- 2026-12-01: Show worked outputs in a clean table (`expression | returns`) with one row per case. Never cram a df plus several expressions and outputs into one code block with `->` / `/` separators, it reads as soup.
- 2026-12-01: "Simple" KB entries means easy to scan, NOT stripped of useful content. When an option has fixed values/modes, keep the full compact table (e.g. merge validate's four modes). Don't cut reference tables to save space.
- 2026-12-01: Knowledge base files live at repo root: `knowledge_base_pandas.md` and `knowledge_base_sql.md` (split by language). Entries must be SIMPLE and short: plain language, one idea, tiny snippet, `_LeetCode <N>_` source line. No verbose multi-bullet entries. Used by the `sql-pandas-review` skill. Why: user wants the KB easy to read and scan, not dense.
