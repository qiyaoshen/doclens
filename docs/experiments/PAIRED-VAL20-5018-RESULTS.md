# Paired rereading decisions on 20 new validation pages

We tested whether an explicit instruction to trace a requested label to its value would improve the choice to reread a document. C1 used the original decision prompt. C2 added a check of the row, column or sentence linking the proposed answer to the requested entity. Both policies could finish or request one crop and answer again using the full page and the crop.

We sampled one question per page with seed 5018 after excluding previously used pages. Both policies received the same single-pass answer for each question. Their execution order alternated across questions. We scored all 20 against the same references using exact match (EM) and average normalized Levenshtein similarity (ANLS). See the [frozen selection](paired-val20-5018.json).

| Result | Shared initial answer | C1 final | C2 final |
| --- | ---: | ---: | ---: |
| Exact matches | 18/20 | 18/20 | 19/20 |
| ANLS | 0.9000 | 0.9389 | 0.9500 |
| Rereads | 0 | 4 | 1 |
| Requests including initial answers | 20 | 44 | 41 |
| Tokens including initial answers | 20,691 | 52,953 | 50,450 |

Both policies corrected question 15155. The meeting table listed five committee members and four attendees on the requested date. Both crops included the date and column headings, and both rereads changed the answer from five to four. Both policies missed question 41716, retaining $187,001.88 for a second-quarter check recorded as $0.00.

C1 made three additional rereads on initially exact answers. Two preserved the answer. On question 58377, the question requested the words inside parentheses. C1 reproduced the surrounding punctuation, changing `4 waves` to `(4 waves)` and losing the exact match. C2 finished on all three. This accounts for the one-question difference in final EM.

C2 saved 2,503 tokens (4.7% relative to C1 including the initial answers). Because the experiment shared the initial calls, actual usage across both policies was 65 requests and 82,712 tokens. These measurements describe a single run on 20 pages with only two initially incorrect answers. Both policies corrected one of those two. The evidence for C2 concerns fewer rereads on this sample; a general improvement in error detection remains unestablished.

The earlier [50-page experiment](VAL50-ABC-5017-RESULTS.md) compared whole strategies with independent initial answers. Report its A/B/C results separately from this shared-answer prompt comparison.
