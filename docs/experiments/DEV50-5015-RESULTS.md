# DEV50-5015 — verified baseline results / 基线结果与逐题分析

[Protocol and reproduction](DEV50-5015.md) · [Handoff](../ITERATIONS.md)

Verified on 2026-11-19. Run: `docvqa-train-dev50-5015`. This is a frozen 50-question training development set, separate from the earlier five-question pilot; no validation/test evaluation is reported.

## Execution and metrics

| Measure | Result |
| --- | ---: |
| Frozen questions / completed | 50 / 50 |
| Reserved model calls | 50 |
| Failed / abstained / not_run / needs_review | 0 / 0 / 0 / 0 |
| ANLS | **0.868** |
| Exact match | **0.82 (41/50)** |
| ANLS=1 / partial / zero | 41 / 3 / 6 |
| Prompt / completion / total tokens | 50,519 / 269 / 50,788 |
| Calls with unknown usage | 0 |
| Mean / maximum observed sample latency | 1.65682 s / 2.139 s |
| Sum of observed sample latencies | 82.841 s |

All requested and returned model names are `deepseek-flash`; all finish reasons are `stop`; stop_reason is `finished`. Settings: thinking disabled, detail high, max_tokens 256, max_retries 0, timeout 60 s. Sum of sample latencies is not measured whole-command wall time. Monetary cost is unestimated and platform billing was not checked.

State checksum, source/dependency hash, original annotation hash, all 50 image hashes/dimensions, manifest/selection hash and saved predictions were verified. A report recomputed in memory equals the saved report exactly. No model call or `.env` read was made during verification; no source, prompt, reference, prediction or metric change was made.

## Review of all nine non-exact answers

All nine original images were visually inspected. The remaining 41 predictions match a reference under the frozen EM policy; they were not all independently visually adjudicated. The categories below are qualitative observations, not additional scoring rules or proven model-internal causes.

For a compact primary grouping of the **nine non-exact cases**:

| Primary review group | Count | IDs |
| --- | ---: | --- |
| Core answer agrees; format or excess scope differs | 3 | 28922, 33566, 39419 |
| Clear disagreement with the requested visible title/value | 4 | 52013, 14568, 7112, 9980 |
| Question/evidence or reference-scope ambiguity | 2 | 37069, 47746 |

These groups do not replace the 50-question metric denominator, reclassify official references, or establish an adjusted accuracy. Individual cases can involve overlapping factors. Six zero-ANLS cases are not equivalent to six confirmed reading failures; two partial-ANLS cases contain materially wrong digits.

### 28922 — 回答范围/冗长

- Question: What type of application is this?
- Prediction: `Application for research contract`
- References: `contract`, `CONTRACT`
- ANLS: 0.000000; EM: 0.
- Local original image: `data/docvqa/documents/gxwg0227_2.png` (relative to the repository root; data is not distributed in Git).

页面顶部 CONTRACT 被勾选，GRANT 未勾选。模型包含正确类型 contract，但附加了 Application for research；参考只接受 contract。未观察到选项识别错误，文本长度差使 ANLS 降至 0。

### 52013 — 标题选择错误

- Question: What is the second title in this document?
- Prediction: `THE MARKETING TOXIC WORKING GROUP`
- References: `DISSEMINATION OF DATA`, `Dissemination of Data`
- ANLS: 0.000000; EM: 0.
- Local original image: `data/docvqa/documents/fjgl0228_6.png` (relative to the repository root; data is not distributed in Git).

原图从上至下的两处下划线标题依次为 THE MARKETING TOXIC WORKING GROUP 和 DISSEMINATION OF DATA。问题询问第二个，模型回答了第一个；字面内容可读，错误涉及标题顺序/选择。

### 37069 — 问题语义/证据选择歧义

- Question: what are the Investments based on?
- Prediction: `cost`
- References: `short-term`, `Short-Term`
- ANLS: 0.000000; EM: 0.
- Local original image: `data/docvqa/documents/tlnf0227_17.png` (relative to the repository root; data is not distributed in Git).

左栏会计政策明确写有 Investments are stated at cost；相邻栏顶部 (2) INVESTMENTS 写有除捐赠证券外的投资 are on a short-term basis。cost 和 short-term 均有原图依据，但回答不同维度。参考选择后者；问题 what are the Investments based on? 不够具体，不能仅凭 0 分判断为字符识别失败，也不据此断言标注错误。

### 33566 — 回答范围/冗长

- Question: what is the position of James W. Brackett ?
- Prediction: `Chief, Estimates and Projections Branch, Foreign Demographic Analysis Division`
- References: `chief`, `Chief`
- ANLS: 0.000000; EM: 0.
- Local original image: `data/docvqa/documents/kjhf0227_1.png` (relative to the repository root; data is not distributed in Git).

FROM 区域为 James W. Brackett, Chief，后续两行为部门名称。模型回答包含 Chief 及完整部门，参考只接受 Chief；核心职位一致，额外内容导致 ANLS=0。

### 47746 — 问题范围/参考范围歧义

- Question: what is the date mentioned in the given page ?
- Prediction: `SATURDAY, AUGUST 4 and SUNDAY, AUGUST 5`
- References: `SATURDAY, AUGUST 4`, `saturday , august 4`
- ANLS: 0.000000; EM: 0.
- Local original image: `data/docvqa/documents/nznm0227_17.png` (relative to the repository root; data is not distributed in Git).

页面同时有 SATURDAY, AUGUST 4 和 SUNDAY, AUGUST 5 两个日期标题。模型列出了两者；参考只接受第一个。问题仅问 given page 上的 date，没有明确指定哪一处；应记录回答范围差异，不把第二个日期视为凭空生成。

### 14568 — 表格数值错误，原因待区分

- Question: How many meetings did A.Singh attend?
- Prediction: `35`
- References: `34`
- ANLS: 0.000000; EM: 0.
- Local original image: `data/docvqa/documents/nnbx0223_18.png` (relative to the repository root; data is not distributed in Git).

A. Singh 对应行显示 34，与参考一致；模型为 35。上一行 S. S. H. Rehman 的值是 35，因此可能读错相邻行，也可能误识别数字；没有定位轨迹，无法确认内部原因。

### 39419 — 金额格式差异

- Question: what is the amount for research in fund balances in 1974  as mentioned in the given page ?
- Prediction: `$3,994,449`
- References: `3,994,449`, `3,994.449`
- ANLS: 0.900000; EM: 0.
- Local original image: `data/docvqa/documents/tlnf0227_31.png` (relative to the repository root; data is not distributed in Git).

右页 CURRENT FUNDS—RESTRICTED / FUND BALANCES 的 Research 行、1974 列为 3,994,449。模型金额一致，额外包含美元符号；最近参考不含该符号，因此 ANLS=0.9、EM=0。

### 7112 — 编号字符错误

- Question: What is RJR program number?
- Prediction: `600038`
- References: `600898`
- ANLS: 0.666667; EM: 0.
- Local original image: `data/docvqa/documents/txcf0004_1.png` (relative to the repository root; data is not distributed in Git).

原图上部 RJR Program # 字段显示 600898，与参考一致；模型输出 600038，中间两位不同。虽有 ANLS 部分分数，编号并不正确。

### 9980 — 手写年份错误

- Question: What is the Agreement Effective date?
- Prediction: `7/1/99`
- References: `7/1/98`
- ANLS: 0.833333; EM: 0.
- Local original image: `data/docvqa/documents/pmmw0023_2.png` (relative to the repository root; data is not distributed in Git).

页面左下 Agreement Effective Date 为手写 7/1/98；上方 Date Agreement Signed 也使用 98 年。模型输出 7/1/99，年份最后一位不符。ANLS 部分分数不表示该日期可直接使用。

## Implications for the next iteration

- Proceed with the existing I04 B design: full-page initial answer → model region localization → one validated crop → model re-answer. Normal path: three model calls and one local image-tool operation; count localization and re-answer usage as well as the initial answer.
- Table rows, program numbers and handwritten dates provide concrete cases for testing additional local observation. Improvement is a hypothesis until a paired run is completed. A wrong initial region, missing table headers/context or title-order information can make a crop unhelpful or harmful.
- Preserve A's prompt, raw results and the frozen metric policy. Any later prompt revision is a separate experiment, with equivalent changes applied to relevant comparison arms or isolated as an ablation; do not credit a prompt change alone to the crop tool.
- Compare on all 50 frozen questions, including the 41 currently exact answers. Record both corrections and regressions, and extra calls/tokens/latency. Human review notes, reference answers and manually identified regions must never become inference inputs.
- Keep two ambiguity cases in the primary scores and discuss them separately. Do not remove them or amend references after seeing the outputs. Training-set development results cannot establish held-out performance or agent gains.

## Artifact identity

Local artifacts remain under ignored `runs/docvqa-train-dev50-5015/`. These hashes identify the files inspected; they are not guarantees of deterministic future model outputs.

| Artifact | SHA256 of file bytes |
| --- | --- |
| `state.json` | `f2fd8da89b57553e781397990d400937f2eb29a3cc07301f9731816a6577dd4f` |
| `predictions.json` | `225d67e60ba9c066fa4902094cf49e441f612fe6cc1b825ee4144e7e87b5748f` |
| `report.json` | `5abc38a6d9d0e37509c3a56a446a1ddedbc5da09661cc3742e5d28a93dd4595b` |

Manifest content hash: `6bd1a062b7d45cd8d9c93d3099426f987df964d36df6355fa0daecee751e3b04`.
