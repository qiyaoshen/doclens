# I05.1 — 本地 OCR 候选区域 / Local OCR candidates

> 以下为 I05.1 当时记录；后续模型选择已在 [I05.2](OCR-SELECTION.md) 实现并通过离线测试，真实问答待执行。

2026-11-20：从已合并 PR #7（`bc1cc57`）创建 `feat/ocr-candidates`。本轮实现独立本地工具，不修改 A/B 的模型请求，不接入自动候选选择或 C 自适应流程。

## 能力与接口

- `src/doclens/tools/ocr.py`：`extract_text(PreparedInput)` 对冻结图像字节调用本地 Tesseract；`parse_tsv()` 严格校验单页 TSV、图像尺寸、像素范围、词层级和置信度。无 shell、密钥读取、上传或重试；60 秒 OCR 超时。EXIF 旋转或尺寸不一致拒绝，不悄悄改变坐标系。
- 生成 `word-…`、`line-…`、`paragraph-…` 编号；所有非空词保留，包括低置信度词。行/段落框取成员词的并集，不代表正确阅读顺序或真实语义段落。编号只在当前页面输出内有效。
- `region_for_candidates()` 验证 1–8 个不同、已知候选 ID，将像素框并集转为现有 Region。没有模型选 ID 的功能；目前人工选择仅用于离线审阅，不能称为自动纠错。
- `src/doclens/ocr_candidates.py`：纯本地预检/批处理入口。每题保存原始 TSV、词与候选、输入摘要、引擎版本、参数和耗时；文件名为输入内容摘要。目录独占、非空拒绝覆盖，不支持恢复。完成样本逐个保存；新版本 summary 标明预期样本数、源码摘要及 in_progress/completed/failed，意外中断保留 in_progress。失败后使用新目录，不把部分产物当完整实验。
- 原始 OCR 文本只在忽略的 runs/ 中保存，不纳入 Git。候选文本是文档数据，后续模型调用必须把它当数据而非指令。

## 环境与复现

本机安装 Tesseract **5.5.4**（Homebrew，含英文字库及依赖；安装过程将 lz4 从 1.10.0 升级为 1.11.1）。无新增 Python 依赖。其他机器需自行安装对应平台的 Tesseract 并保证在 PATH；macOS 可 `brew install tesseract`。英文语言为 eng，页面分割模式为 psm=3。

本次本机英文模型 `/opt/homebrew/share/tessdata/eng.traineddata` SHA256：`7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2`。模型文件未提交；不同安装源/版本可能产生不同 OCR 结果。当前逐题元数据记录引擎版本和设置，未自动记录语言模型摘要，此处补记实测环境。

格式依据：[Tesseract 官方 TSV 文档](https://tesseract-ocr.github.io/tessdoc/Command-Line-Usage)。该格式提供词、行、段落层级及像素框。

```bash
uv run --locked python -m doclens.ocr_candidates \
  --manifest runs/manifests/docvqa-localization-v2-diag15.json \
  --image-root data/docvqa \
  --output-dir runs/docvqa-ocr-candidates-diag15-v2
```

以上仅预检；加 `--execute` 运行本地 OCR，**不调用 DeepSeek，不计 API 费用**。最多一次 OCR/样本，失败停止，不自动重试。示例新目录 v2 与下方首轮实测目录分开；无需为已有结果重跑。

## 本轮真实离线结果

首轮 `runs/docvqa-ocr-candidates-diag15`：15/15 处理完成；5,386 个词，1,208 个行/段落候选（两种层级会重叠，不是 1,208 个独立区域）。OCR 记录耗时合计 12.329740 秒，API calls=0。这不是问答实验，没有 ANLS/EM 新分数。该首轮产物先于批处理状态字段完善而生成，保留不改写；15 个完整逐题文件均已核验。

| 诊断题 | 实际发现 | 意义 |
| --- | --- | --- |
| 7112 项目编号 | line-0007 含完整 600898，离线裁剪覆盖标签及编号 | 候选中存在可用证据；未经过模型自动选择或重答 |
| 2636 碳酸钙数值 | line-0049 是 Calcium Carbonate，line-0075 是 178.6；两框并集可完整保留同一行证据 | OCR 将列拆开，未来允许选多个 ID；不能依赖候选编号相邻来找同一行 |
| 14568 A.Singh | 该目标行被漏识别，表格只识别部分其他行 | 不能以 OCR 文本缺失推断原图没有答案 |
| 52013 第二个标题 | 第一个标题存在，第二个标题漏识别 | 单靠候选选择可能仍无法回答，应保留原图及无合适候选的路径 |
| 22926 家庭邮编 | Home Address 行存在但手写值识别差，未准确识别 77005 | 文字误差与几何候选可用性应分开评估 |

已人工选择并重建 7112 和 2636 的候选并集裁剪，目视确认文字与数值都在图内；这些人工选择只作工具验证，不进入模型输入或作为自动效果报告。未对全部候选做人工完整性标注。

## 验证与后续

116 项离线测试通过（原 107 加 9 项），覆盖层级分组、排序稳定性、低置信度保留、空页、尺寸/越界/重复词/非有限值、未知/重复候选、像素映射、冻结字节调用、缺失后端、超时/错误脱敏、预检不执行和输出不覆盖。真实 15 图解析通过，另有两例实际裁剪目视核验。

下一步先设计候选选择响应（已知 ID 列表或没有合适候选），再在独立策略中接入预算、保存和评测；上限、文本长度、候选数过多时的处理、OCR 失败/遗漏、模型返回未知 ID 等都应明确，不能默认取第一项或静默丢弃候选。候选数量本轮单页最多 276，不能无限塞入提示词。继续保留整页视觉输入；OCR 不作为答案真值。当前只交付工具基础和候选诊断，模型选择与自适应循环尚未实现。

English summary: PR #7 is merged and main verified. I05.1 adds standalone local Tesseract OCR, strict TSV parsing, stable per-page line/paragraph candidates, explicit ID-to-region union and a no-API batch CLI. Tesseract 5.5.4 processed all 15 diagnostic images in 12.33 s, producing 5,386 words and 1,208 overlapping candidates. Two manually selected candidate crops contain the desired program number and calcium carbonate value, but the A.Singh row and second heading were omitted by OCR. These are tool checks, not automatic QA gains. Model candidate selection, bounded fallback and integration remain next steps; 116 offline tests pass.
