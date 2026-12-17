# Test PDFs: what each one is for

All three are fictional, so facts can't come from the LLM's memory (good for testing grounding).

## 01_clean_paper.pdf (baseline)
Expect: 4 pages, ~900-2100 chars each, headings intact.
Sample facts for later eval questions:
- Number of apiaries studied: 42 (p1)
- Yield increase within 500 m of hives: 23 percent (p1, p3)
- Winter colony loss urban vs rural: 17 vs 29 percent (p3)
- Recommended hive cap: 6 per sq km (p3, in the Discussion; corrected from p4 on 2026-12-17)
- Not in document (for "answer absent" test): the budget of the study, the funding agency

## 02_two_column_table.pdf (layout stress)
Page 1 is two-column: check whether extraction reads down column 1 then column 2, or interleaves lines.
Page 2 has tables: check whether rows survive as readable text.
Sample facts:
- Churn fell from 6.1 to 4.8 percent (p1)
- East region growth: 27.6 percent; West was the only region to shrink, -1.8 (p2 table)
- Total Q3 revenue: 1614 lakh rupees (p2 table)
- Enterprise plan: 48 customers at Rs 6,500/month (p2 table)
- Contradiction (good eval case): p1 says "Sales grew across all four regions", but the p2 table shows West shrank.

The full evaluation set, with exact evidence quotes and pages checked by a test, is [../eval/questions.json](../eval/questions.json).

## 03_scanned_contract.pdf (failure case)
Image only: PyMuPDF returns 0 chars. Your extractor must detect this, log a warning, and not crash or emit empty chunks.
(If you later add OCR, facts: 24 month term, 90 days notice, Rs 2,50,000/month, arbitration in Mumbai.)