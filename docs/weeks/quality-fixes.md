# After Week 8: Quality fixes from the evaluation

**Status:** done 2026-12-17, committed on branch `quality-fixes` and merged into `master`. Backend 287 tests passing.
- [ ] I have read `_page_text` / `_table_rows` in `extract.py` and `resolve_section_citations` in `rag.py`, and can explain every line.
- [ ] I can explain why the prompt rule and the near-duplicate filter were removed.

**The numbers are in [evaluation-report.md, section 9](../evaluation-report.md#9-after-the-quality-fixes).** This file explains how the fixes work and how to talk about them.

## 1. Goal
Week 7's evaluation ended with three cheap fixes, each aimed at named failing questions:

| Fix | Target questions | Outcome |
|---|---|---|
| Stop the model citing the document's section numbers (`[3.2]`) | q32, q41 | Prompt rule: **failed**. Code repair: **worked** |
| Extract tables as rows with column names | q15, q26 | **Worked** for q26 and q41; q15 still fails |
| Drop near-duplicate passages | q19 | **Not made**: the diagnosis was wrong |

The rule for this work: **a fix counts only if a full answer run shows it**, and only if the fix explains the changed answers.

```
Week 7 code ──run 0──> 33/42   (identical to Week 7: runs are repeatable)
 + prompt rule ──run 1──> 35/42   (target not fixed; 2 unrelated flips)
 + tables ──run 2──> 34/42   (tables +2; rule broke q35; flips gone)
 tables + citation repair, no rule ──run 3──> 36/42   (+3, all explained, no losses)
```

## Concepts from zero

| Term | Meaning | Here |
|---|---|---|
| **Ablation / one change at a time** | Measure each change separately, so you know which one caused what | Rule alone (run 1), then rule + tables (run 2) |
| **Repeatable run** | Same code, same input -> same output. Needed before comparing two versions | Model unloaded before each run: run 0 = Week 7, 50/50 answers word for word |
| **Unrelated flip** | An answer that changes between runs for a reason the change doesn't explain | Run 1 added one prompt sentence; the injection and contradiction questions flipped to correct, then back |
| **Post-processing** | Fixing the model's output in code instead of asking the model to behave | `[3.2]` -> `[1]` after generation |
| **Table detection** | Finding a table's grid from the lines drawn on the page | PyMuPDF `page.find_tables()` |
| **Near-duplicate** | Two passages whose embeddings are almost identical (cosine similarity close to 1) | Copies in the sample report score 0.997-0.998 |
| **Wrong diagnosis** | The failure analysis named a cause that a direct check disproves | q19: the "missing" passage was in the top 3 all along |

## 2. What's in the repo

| File | Change |
|---|---|
| [backend/extract.py](../../backend/extract.py#L53) | `read_pages` now calls **`_page_text(page)`**: plain text for pages without tables. On a page with tables, each table is rewritten by **`_table_rows`** as one line per row, `Header: value; Header: value.` |
| [backend/rag.py](../../backend/rag.py#L47) | **`resolve_section_citations(answer, passages)`**: `[3.2]` becomes the number of the one passage with the heading "3.2 ...". The prompt is unchanged from Week 7. |
| [backend/app/ask.py](../../backend/app/ask.py#L87) | Calls the repair on the answer before reading its citations |
| [backend/eval/evaluate_answers.py](../../backend/eval/evaluate_answers.py#L80) | Same repair, so the eval grades what `/ask` returns. Saves `raw_answer` when the repair changed something |
| [backend/eval/questions.json](../../backend/eval/questions.json) | Evidence quotes of the 5 table questions rewritten to the new row text (`Plan: Pro; Customers: 610`) |
| [backend/eval/results/answers_after_fixes.json](../../backend/eval/results/answers_after_fixes.json) | **New.** All 50 answers of the final run |
| [backend/tests/test_retrieval_quality.py](../../backend/tests/test_retrieval_quality.py) | Regression floor raised from 41 to **42/42** |
| Tests | 4 in `test_extract.py`, 8 cases in `test_rag.py`, 1 in `test_ask.py`; `test_api.py` expects 9 chunks for the report (was 8) |

## 3. How it works

### Tables as rows
1. `page.get_drawings()`: if the page has no drawn lines, return `page.get_text()` as before. This keeps every page without lines as fast as before, and the text identical.
2. `page.find_tables()` finds tables from their ruling lines and gives each cell's rectangle.
3. Each cell is read with `page.get_textbox(cell)`, which is normal text extraction inside the rectangle. The finder's own cell text was garbled: `18.6` came out as `186\n.`.
4. The first row is the header. Every other row becomes `Plan: Pro; Customers: 610; Avg price (Rs/month): 799.` (empty cells skipped).
5. The page is rebuilt from its text blocks in reading order. A block whose middle lies inside a table is replaced by that table's rows, once, where the table starts. Text around the table stays where it was.

Real example, page 2 of the sample report:
```
Before: Plan
        Customers
        Avg price (Rs/month)
        Basic
        1,240
        299
        Pro
        610
        799
After:  Plan: Basic; Customers: 1,240; Avg price (Rs/month): 299.
        Plan: Pro; Customers: 610; Avg price (Rs/month): 799.
```
Why it helps search: the question "How many customers are on the Pro plan?" shares the words *customers*, *Pro* and *plan* with the row now. Before, it only shared "Pro", and the chunk ranked 8th of 8. Why it helps the model: the number sits next to its column name, so it can't be read from the wrong column.

### Citation repair
```
answer   "From the third consecutive day of sickness, a medical certificate is required. [3.2]"
passages [1] "3.2 Sick leave Up to 10 days of paid sick leave ..."  [2] ...  [3] ...
regex    \[(\d+(?:\.\d+)+)\]          finds [3.2]: a dotted number, never a passage number
heading  (?<![\w.])3\.2\s+[A-Z]      "3.2" not inside a longer number, then a capitalised word
found    only passage 1 has it  ->  "[3.2]" becomes "[1]"
```
- If no passage, or more than one, has the heading, the citation stays as it is. `cited_numbers` then ignores it, as before. **It never guesses.**
- It runs before `is_not_found` and `cited_numbers`, so the saved chat history and the citation chips show the repaired answer.

## 4. Design decisions

| Decision | Why | Cost |
|---|---|---|
| Repair citations in code, not with a prompt rule | The rule was measured twice and didn't stop `[3.2]`; it caused a new `[5.3]` (q35). Code does the same thing every time and can be tested | Only handles dotted section numbers, and only when the heading is in a retrieved passage |
| Keep the Week 7 prompt | Any prompt change moves a few unrelated answers. With no measured benefit, the rule wasn't worth that | None |
| Tables via ruling lines (`find_tables`) | Built into PyMuPDF, already a dependency; finds both sample tables exactly | About 1.2 s per page with drawn lines; tables without lines aren't found |
| Skip pages without drawings | Pages with no lines can't have a ruled table; checking for drawings is nearly free | A page with a decorative line still pays the 1.2 s |
| Read cells with `get_textbox` | The finder's cell text loses spaces and moves punctuation | A second read of each cell; negligible next to `find_tables` |
| `Header: value; ...` rows | Puts the column name next to every number, for both search and the model, in plain text the chunker already handles | Rows are longer: prompts grew by about 22 tokens at the median |
| Rewrite the 5 evidence quotes | The old flattened quotes no longer exist in the extracted text, so the grader would call every table answer a miss | The eval set depends on the extractor; the evidence-page test checks the new quotes |
| Raise the regression floor to 42/42 | The test should fail on any drop from what was measured | None |
| Drop the near-duplicate filter | It changed the top 3 of 1 question in 50, and that question's evidence was missing either way | None. Keeping it would have been code with no measured benefit |

## 5. What was measured
All on 2026-12-17, same laptop, same session, model unloaded before every run. Details: [report section 9](../evaluation-report.md#9-after-the-quality-fixes).

| Run | Answerable | Tables | Answers identical to run 0 | Median s per answer |
|---|---|---|---|---|
| 0: Week 7 code | 33/42 | 2/5 | 50/50 (and identical to Week 7's saved answers) | 20.5 |
| 1: + prompt rule | 35/42 | 2/5 | 41/50 | 18.5 |
| 2: + tables | 34/42 | 4/5 | 34/50 | 17.9 |
| 3: tables + repair, Week 7 prompt | **36/42** | **4/5** | 40/50 | 19.9 |

- **Final run (run 3):**
  - 36/42 answerable correct and cited; 8/8 unanswerable said "not found";
  - number check 36/37 (only q06);
  - 43 of 48 cited passages hold the evidence (Week 7: 40/45);
  - no retrieval misses in the answer run.
- **Retrieval with table rows:**

  | Scope | Recall@1 | Recall@3 | Recall@5 | Precision@3 | MRR |
  |---|---|---|---|---|---|
  | Within the document | 0.76 | **1.00** (42/42) | 1.00 | 0.49 | **0.90** |
  | All documents | 0.76 | 0.95 (40/42) | 0.98 | 0.47 | 0.88 |

  Week 7 had Recall@3 0.98 within the document and 0.93 across all, with MRR 0.88 / 0.86.
- **Extraction time:**

  | Document | Before | After |
  |---|---|---|
  | Report | 4 ms | 1,253 ms |
  | Handbook | 9 ms | 1,217 ms |
  | Paper | 3 ms | 4 ms |
  | Scanned PDF | 1 ms | 1 ms |

  Only 2 of the 12 sample pages have drawn lines.
- **In Docker** (image rebuilt; same API measurements as Week 8):

  | | Week 8 | Now |
  |---|---|---|
  | Upload, report | 300 ms | 2,330 ms |
  | Upload, handbook | 660 ms | 1,775 ms |
  | Upload, paper | 587 ms | 583 ms |
  | `/search` p50 | 72 ms | 74 ms |
  | Recall@3 through pgvector | 41/42 | **42/42** |

  The table finder costs more in the container than natively: +2.0 s for the report there, +1.2 s natively.
- **Near-duplicates:**
  - real copies in the report score cosine 0.997-0.998;
  - a 0.99 filter changed 1 question's top 3 (q26), with no effect on its result;
  - 0.95 would have dropped a distinct passage about churn (0.976).
- **Answer time:** no change you could measure (20.5 s vs 19.9 s median). The prompt median grew from 630 to 652 tokens.

## 6. Failure cases

| Case | Handled? |
|---|---|
| Model cites `[3.2]` and passage 1 has "3.2 Sick leave" | **Yes:** becomes `[1]` (tested) |
| Two passages contain "3.2 ..." | **No guess:** citation left as is, then dropped (tested) |
| Model cites `[3]` meaning section 3 | **No:** can't be told apart from passage 3 |
| Table without ruling lines | **No:** found by nothing, stays flattened |
| Table spanning two pages | **Not tested.** Each page's part would get its own header row only if the header repeats |
| Table with merged or empty cells | Empty cells are skipped; merged header cells **not tested** |
| Page with a decorative line but no table | Pays ~1.2 s for `find_tables`, then plain text |
| Model ignores a retrieved table row (q15 "total") | **No:** a model failure; the row was in the prompt |
| Contradiction in the passages (q19) | **No:** both sides were retrieved; the model missed it |
| A prompt change flips unrelated answers | Guarded by process: only count gains the change explains, and keep the prompt unchanged without a reason |

## 7. Tests
287 backend tests (+13 since Week 8).

| Test | Proves |
|---|---|
| `test_table_rows_keep_their_column_names` | The report's rows come out as `Region: Total; Q2 Revenue: 1465; Q3 Revenue: 1614; ...`, `-1.8` keeps its sign and decimal, and the flattened `Pro 610 799` is gone |
| `test_text_around_a_table_is_kept_once_in_order` | Sentences around the tables appear once, each table once, in page order |
| `test_handbook_table_values_with_commas` | `Rs 6,000` and `Mumbai, Delhi, Bengaluru` survive inside a row |
| `test_pages_without_tables_are_unchanged` | Pages with no table give exactly `page.get_text()`, so Week 1's behaviour is kept |
| `test_section_numbers_cited_as_passages_are_resolved` (7 cases) | `[3.2]` -> `[1]`, `[4.3.1]`, two section citations in one answer, `[1]` left alone, `v3.2` / `13.2` not mistaken for "3.2", unknown section left as is |
| `test_a_section_heading_in_two_passages_is_not_guessed` | Ambiguous heading -> unchanged |
| `test_a_cited_section_number_becomes_the_passage_number` | Through `/ask` with a fake LLM answering `[4.3]`: the response cites the passage with "4.3 Hotels" |
| `test_recall_at_3_does_not_drop` | Now fails below 42/42 |

## 8. How to run it
From `backend/`:
```
python -m pytest tests/test_extract.py tests/test_rag.py tests/test_ask.py -q
python eval/evaluate_retrieval.py                                  # Recall@3 42/42 within the document
python eval/evaluate_answers.py --only q26,q32,q35,q41             # the questions the fixes changed
python eval/evaluate_answers.py --out eval/results/answers_after_fixes.json   # full run, ~16 min
```
For repeatable runs, unload the model first: POST `{"model": "llama3.2:3b", "keep_alive": 0}` to `http://127.0.0.1:11434/api/generate`.
Uploaded documents keep their old chunks: delete and re-upload a PDF to get its tables as rows.

## 9. Interview questions

**Your evaluation found problems. What did you do about them?**
I picked the three cheapest fixes from the failure analysis and measured each with the full 50-question run. Two worked, and answerable accuracy went from 33 to 36 of 42 with no losses:
- tables extracted as rows with their column names;
- citations of the document's section numbers mapped back to the passage.

The third fix was never made, because a direct check showed its diagnosis was wrong. And the first version of the citation fix, a prompt rule, didn't work at all.

**Why didn't the prompt rule work?**
I added "Only 1 to 3 are passage numbers; section numbers are not" to the prompt. In two runs, the 3B model still cited `[3.2]`, and on another question it started citing `[5.3]`. Small models don't reliably follow formatting rules like that. The problem is mechanical, so I fixed it in code. A dotted number can never be a passage number, so I look for the one passage that holds the heading "3.2 ...". If exactly one does, I replace the citation with that passage's number. If none or two do, I leave it and it's dropped, as before. It's deterministic and tested, and it fixed both answers.

**How did you handle tables in PDFs?**
Plain extraction reads a table cell by cell, so a row became "Pro 610 799", far from its column names. Search ranked that chunk last for "How many customers are on the Pro plan?". Now PyMuPDF's table finder locates tables by their drawn lines, and I write each row as "Plan: Pro; Customers: 610; Avg price: 799". That row now matches the question's words, and the model sees which number is which. Recall@3 went to 42 of 42, and table questions from 2 to 4 of 5.

The cost is about 1.2 seconds per page with drawn lines, so I skip pages that have none. The limit: a table without lines isn't found.

**How do you know an improvement is real and not noise?**
- **Repeatability first.** With the model unloaded before each run, rerunning the old code gave the same 50 answers word for word, so differences come from the code.
- **Then explanation.** Adding one sentence to the prompt changed 9 answers. Two of them were unrelated questions that became correct, then went back in the next run. So I count a gain only when the change explains it. The final +3 all are: two answers now have the table rows, and one citation was rewritten by the repair.

**Tell me about a time your diagnosis was wrong.**
In Week 7 I guessed that a contradiction question failed because near-duplicate paragraphs pushed the contradicting table out of the top 3. Before building the filter, I checked: both sides of the contradiction were already in the top 3. The model had them and missed it. The filter changed the top 3 of only 1 of 50 questions, with no effect. I also found the threshold was delicate: copies scored 0.997, but 0.95 would have dropped a genuinely different passage. So I removed it rather than keep code with no measured benefit.

**What's left, and what would you do next?**
Six failures, and in all six the right passage was retrieved: a table total, a date rule, a two-passage question, a contradiction, a wrong citation and a prompt injection. That's the 3B model's reading. Next I'd try a larger model, behind the same `generate()` interface. I'd also add the number check at answer time to drop citations whose passage doesn't contain the answer's numbers.

**Isn't it overfitting to fix the exact documents you test on?**
Partly, and the report says so: I wrote both fixes knowing those documents. Both are general mechanisms, though: ruled tables and numbered section headings are common in real PDFs. And the tests check behaviour, like no guessing when a heading appears twice, not just the sample answers. New documents would be the real test.

## 10. Check yourself
1. Why can a cited `[3.2]` never be a passage number, while `[3]` is ambiguous?
2. What does the repair do when two passages contain "3.2 ..."? Why is that the safe choice?
3. Why does `_page_text` call `page.get_drawings()` before `find_tables()`?
4. Why read cells with `get_textbox` instead of the table finder's own text?
5. Why did the evidence quotes in `questions.json` have to change, and what would have happened if they hadn't?
6. Run 1 scored 35/42, higher than run 2's 34/42. Why wasn't run 1's prompt rule kept?
7. What check showed the near-duplicate diagnosis was wrong?
8. Already-uploaded documents don't get table rows. Why, and what would you do in production?

## 11. Carried forward
- The Docker image is rebuilt with these fixes. PDFs uploaded before need a delete and re-upload to get table rows.
- Record the demo video ([demo-script.md](../demo-script.md)).
- Next quality step, not started: a larger model for the 6 remaining failures, and the number check at answer time (q06).
