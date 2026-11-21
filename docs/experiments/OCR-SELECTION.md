# I05.2 — OCR 候选选择与重读 / OCR selection and rereading

2026-11-20：在 `feat/ocr-candidates` 接入 B 的可选定位方式。133 项离线测试通过，同一 15 题预检通过；执行前未发起真实模型调用。后续开发者已完成运行并核验：45 次请求，最终 EM 11/15、ANLS 0.733333，1 次纠正和 1 次指标退化；见 [完整结果](OCR-SELECTION-RESULTS.md)。前置准备见 [I05.1](OCR-CANDIDATES.md)。

## 流程与边界

1. 请求前核对固定清单、图片和全部 OCR 文件；从原始 TSV 重建候选并校验，不能把人工编辑的候选框直接作为输入。
2. 第一次调用：整页图片＋原问题，得到初答，沿用 A。
3. 第二次调用：整页图片＋问题＋OCR 行/段落候选的编号、文字和像素框。要求严格返回 `{"selected_ids":["line-0001"]}`；没有合适区域可返回空列表。模型不接收初答或参考答案，候选文字仅作为数据。
4. 本地验证 1–8 个不同且已知的编号，计算框并集，再沿用既有边距/缩放规则裁剪。多选可以把分散的标签与数值放入同一矩形，但不能保证语义上是同一行。
5. 第三次调用：原图＋裁剪图＋原问题重答；不直接传 OCR 文字、初答或标准答案。

这是固定 B 流程的独立变体，尚不是 C 自适应循环。未传 `--ocr-dir` 时，原 B 的模型生成 bbox 流程不变。保留 `initial/localize/reread` 三阶段记录；本变体以 `localization_source=ocr_candidates`、`localization_protocol=ocr_selected_ids_v1` 和候选摘要区分。

## 限制与回退

- 每页最多 300 个候选，序列化选择输入最多 60,000 字符；超限不静默删减。当前 15 页最多 276 个候选、47,943 字符，全部通过。这不是 token 或金额上限。
- 无候选/超限：保留初答，正常情况下只调用一次。空列表或非法编号/JSON：保留初答，正常情况下调用两次。合法选择、裁剪与重读：最多三次。截断响应不作为合法选择。
- 定位前必须剩余两次请求额度；不追加修复请求，不回退到另一次模型 bbox 定位。异常、中断及保存失败沿用 B 的保守停止/恢复规则，不自动重发不明请求。
- OCR 漏行或错字不等于原图不存在答案。模型始终可以查看原图，也可以拒绝选择；保留初答不代表初答正确。
- 后续重答仍可能把正确答案改错。离线评分同时统计初答→最终的纠正、退化与 ANLS，全部 15 题均在分母中。

## 执行命令

在仓库根目录执行。复用已完成的本地 OCR，不需要重新运行 Tesseract。

预检（不读取账号、不调用 API、不创建运行目录）：

```bash
uv run --locked python -m doclens.inspection run \
  --manifest runs/manifests/docvqa-localization-v2-diag15.json \
  --image-root data/docvqa \
  --ocr-dir runs/docvqa-ocr-candidates-diag15 \
  --run-dir runs/docvqa-ocr-selection-diag15 \
  --max-calls 45
```

实际实验（会上传整页/局部图与 OCR 候选并产生 API 费用）：

```bash
uv run --locked python -m doclens.inspection run \
  --manifest runs/manifests/docvqa-localization-v2-diag15.json \
  --image-root data/docvqa \
  --ocr-dir runs/docvqa-ocr-candidates-diag15 \
  --run-dir runs/docvqa-ocr-selection-diag15 \
  --max-calls 45 --execute
```

离线评分（无 API 调用）：

```bash
uv run --locked python -m doclens.inspection score \
  --run-dir runs/docvqa-ocr-selection-diag15 \
  --annotations data/docvqa/annotations/train_v1.0_withQT.json
```

需要恢复时，在完全相同的执行命令后加 `--resume`，不要修改源码、OCR 输入、配置或预算。已终止的题目跳过，不自动补做其剩余阶段；新的尝试使用新目录。`--baseline-run` 只接受相同清单的 A 运行，不能填写旧 B 目录。

## 产物与评测

- 新目录保存 `state.json`、校验过的 `ocr-inputs.json`；评分生成 `predictions.json`、`report.json`。原始 TSV 仍保存在 OCR 准备目录，运行快照保留候选及源文件摘要。全部位于 Git 忽略目录。
- 恢复时要求原 OCR 目录可用且摘要不变；离线评分使用运行内快照，无需原 OCR 目录、图片或账号。不要单独移走 `ocr-inputs.json`。
- 轨迹保存所选编号、并集区域、裁剪坐标与图像摘要；读取状态时核对选择响应和裁剪轨迹一致。
- 报告分别记录请求次数、已知 tokens、未知用量、回退原因及本地 OCR 准备耗时。准备耗时 12.329740 秒独立报告，不包含在本次问答耗时中；比较总流程成本时需一并列出，不能把预计算当免费步骤。
- 对比上一轮 `runs/docvqa-evidence-prompt-diag15`，检查最终分数、各自初答→最终的纠正/退化、选区完整性和费用。OCR 文本会增加输入 tokens，45 次请求上限不等于固定金额。
- 本批是有意选择的训练集诊断题，已用于多轮开发；不能据此推断全量准确率。跨运行初答可能波动，不能把所有最终差异归因于定位方式。是否保留该变体需依据真实结果，之后再做更广范围/保留数据验证。

## 文件与验证

- `ocr_selection.py`：OCR 产物核验、输入上限和编号响应解析。
- `models/client.py`：候选选择提示词与请求适配。
- `inspection.py`：可选定位源、快照、预算、回退、恢复与报告字段。
- `tests/regression/test_ocr_inspection.py`：17 项新增测试；连同 I05.1 的 9 项，总计 133 项通过。覆盖正常三次调用、多框并集、空/非法/截断选择、超限、答案隔离、快照损坏、预算、保存中断、恢复不重复请求及离线评分。

English summary: Optional `--ocr-dir` replaces B's generated bbox with selection of validated OCR candidate IDs. Initial answering and image-based rereading remain unchanged. The program unions selected boxes, keeps the initial answer when selection fails or declines, and allows at most three requests per question. Frozen OCR snapshots support audit and offline scoring. All 133 offline tests and the 15-question preflight pass; real QA results are now verified in the [results report](OCR-SELECTION-RESULTS.md). Use the commands above for preflight, billable execution (45-call cap) and offline scoring. Adaptive C remains planned.
