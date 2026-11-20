# DocVQA 数据与离线评分 / Data and offline evaluation

[中文指南](../design/README.zh-CN.md) · [English guide](../design/README.en.md) · [交接记录](../ITERATIONS.md)

## 当前范围

本页描述 I02 数据/指标接口；I03 的固定清单、批量运行和恢复见[实验运行说明](../experiments/README.md)。

I02 支持原版单页 DocVQA（2020 Task 1 / SP-DocVQA）的本地标注 JSON，
不是多页 DocVQA、DocVQA 2026 新竞赛或 Hugging Face Parquet 的通用加载器。
本轮提供数据适配与离线评分，不自动下载数据、不调用模型、不批量生成预测。

格式参考 [DocVQA 官方数据说明](https://site.docvqa.org/datasets)。实际数据须从该页面链接的 RRC 门户登录下载，
并遵守下载页的使用条件；公开研究数据不等于可以无条件再分发。真实数据已准备在本地并保持不纳入 Git；来源、校验值和当前进展见[五题试跑记录](PILOT-5015.md)。
真实数据结果见[50 题 A 基线](../experiments/DEV50-5015-RESULTS.md)（ANLS=0.868、EM=0.82）和 [B 对照](../experiments/DEV50-5015-B-RESULTS.md)（ANLS=0.862167、EM=0.80；39 题完成查看、11 题保留初答）。不要把虚构样例分数或小规模开发集结果当作全量数据集效果。

## 获取与目录约定

后续准备真实数据时，获取原版单页数据的标注和图片，并保留下载包中的相对路径。例如：

```text
data/docvqa/
── train/
   ├── annotations.json
   └── documents/
       └── <page>.png
```

这里 `annotations.json` 是示意文件名；调用时传入实际文件路径，无需改名。
若标注的 image 是 `documents/<page>.png`，`image_root` 应传 `data/docvqa/train`，不能再传其 documents 子目录。
根目录 `/data/` 和 `/runs/` 已加入 `.gitignore`；源码 `src/doclens/data/` 不受影响。
获取真实数据后，在交接记录补充下载来源、标注版本、日期和文件校验值；固定子集清单和哈希已在 I03 实现。
开发使用 train 的固定子集；最终保留验证集不用于反复调参。无参考答案的 test split 只能推理，不能本地评分。

## 数据接口与答案隔离

标注顶层是含 `data` 数组的对象，每题读取 `questionId`、`question`、`image`；评分另外读取 `answers`。
编号转为字符串，拒绝重复编号（包括整数 42 与字符串 "42"）、空问题、越界路径和缺失文件。
允许标注存在额外字段，但绝不把整条字典交给模型。

| 接口 | 返回内容 | 是否读取参考答案用于输出 |
| --- | --- | --- |
| `load_inputs(annotation_path, image_root)` | `QASample(sample_id, qa_input)`；QAInput 仅有图片路径和问题 | 否，answers 不参与构造；移除/改写它不会改变请求 |
| `load_references(annotation_path)` | `ReferenceRecord(sample_id, answers)` | 是，仅供离线评测 |
| `from_baseline(sample_id, result)` | `Prediction`，包装 I01 的 QAResult | 否，不更改单次基线 JSON |
| `load_predictions(path)` | 项目预测记录列表 | 否 |
| `evaluate_run(references, predictions)` | 总分、数量、状态计数与逐题分数 | 是，按编号对齐 |

加载器在内存中解析原始 JSON，然后按白名单构造对象；这是接口层面的隔离，不是操作系统权限隔离。
调用模型时只能传 `sample.qa_input` 给 `prepare_input()`，不能传原始标注或 references。

纯本地输入加载示例（在仓库根目录运行，无模型请求）：

```python
from pathlib import Path
from doclens.data.docvqa import load_inputs
from doclens.service import prepare_input

samples = load_inputs(Path("tests/fixtures/docvqa_synthetic.json"), Path("examples"))
prepared = prepare_input(samples[0].qa_input)
print(samples[0].sample_id, prepared.size)
```

## 预测文件与离线命令

预测文件是 JSON 数组。每题必须包含下面四个字段；这属于 DocLens 内部格式，不是竞赛提交格式。

```json
[
  {"sample_id": "1", "answer": "2026-11-20", "finish_reason": "stop", "status": "completed"}
]
```

`status` 可为 `completed`、`failed`、`abstained`、`not_run`、`needs_review`。
`answer` 和 `finish_reason` 可以是 null；completed 的非空答案还需 finish_reason=stop 才能评分。
未运行的题可以不出现在预测数组中，评分器仍补成 not_run 并计零分。
此通用预测接口只处理评分状态，不直接接受 B 的 limited 执行状态。I04 的 [B 评分适配](../experiments/FIXED-INSPECTION.md)将保留的完整答案映射为评分输入，并单独保存 execution_status；已加入自身修正率和 A/B 配对报告。

在仓库根目录执行：

```bash
uv run --locked python -m doclens.evaluation --annotations tests/fixtures/docvqa_synthetic.json --predictions tests/fixtures/predictions_synthetic.json
```

虚构样例共 3 题：1 题正确、1 题 UNKNOWN、1 题无预测。预期 ANLS 和 EM 都为 1/3，
状态计数 completed=1、abstained=1、not_run=1。这两个 JSON 是人工测试数据，不是模型生成结果。
报告输出到 stdout，输入错误到 stderr，退出码为 2；成功生成报告返回 0，不代表分数达标。
整个命令不读取 `.env`、不加载图片、不构造模型客户端。

## 冻结的评分口径（i02-v1）

DocVQA 论文使用 ANLS 以容忍轻微字符错误，并以精确匹配衡量完全正确的答案。
参见 [原论文 §5.1](https://arxiv.org/html/2007.00398v3#S5.SS1)。
本实现的 ANLS 规范化和阈值对照 [Google Research Pix2Struct 实现](https://github.com/google-research/pix2struct/blob/main/pix2struct/metrics.py)：

- ANLS：预测与每个答案都仅调用 `lower()`，**保留首尾及内部空格**；字符编辑距离除以较长字符串长度。
  距离严格小于 0.5 时取 `1 - distance`，等于或大于 0.5 时取零；多个参考答案取最高分。
- EM：本项目冻结为 `lower().strip()` 后完全一致；不移除标点、不合并内部空格、不变换数字格式。
  此规则独立于 ANLS，不声称与所有外部项目的 EM 相同。
- 两项报告都是 0–1 的平均值。空预测、失败、截断、待核查、未运行均为零；UNKNOWN（忽略大小写和首尾空白）按项目拒答标记计零。
- 分母为**传入标注文件的全部题目**，不按已有或成功预测筛选。重复/未知预测编号、空参考集合、缺失/空参考答案直接报错。
- 报告同时记录 `metric_policy`、总题数、预测记录数、状态计数与逐题分数；不包含参考答案、图片 Base64 或密钥。

关键手算例：abc/abd 的 ANLS 为 2/3；ab/ac 的归一化距离恰好 0.5，ANLS 为 0；
" abc "/"ABC" 的 ANLS 为 0.6，EM 为 1。项目明确处理空输入，而非允许除零。
本轮核对了公开实现的规则并做确定性测试；尚未与 RRC 官方评测服务器对跑，未声称排行榜一致性认证。

## 测试与后续

```bash
uv run --locked python -m unittest discover -s tests -v
```

43 项离线测试通过：I01 的 22 项加 I02 的 21 项。新测试覆盖数据隔离（实际请求参数不随参考答案改变）、
重复编号、路径/符号链接越界、缺失图片、指标阈值、多答案、空值和完整分母。
I03 已接入固定清单、批量基线、结果保存/恢复及调用上限，全部测试增至 63 项；已完成虚构图片的单题真实调用与评分核验，并已完成真实 DocVQA 五题训练集试跑（ANLS=0.977778、EM=0.8），详见[试跑结果](PILOT-5015.md)；尚无正式基准评测，未增加运行依赖。

## English quick reference

I02 supports local JSON annotations for original single-page DocVQA, following the official format linked above.
Download real annotations/images through the official RRC portal when ready; record the actual version/source/checksums and observe its terms.
Real data is available locally but is not included in Git; see [pilot results](PILOT-5015.md). Root-level data/ and runs/ are ignored; fixtures are synthetic and use the existing example image.

`load_inputs()` returns IDs plus answer-free QAInput objects; `load_references()` independently returns evaluation-only answers.
Image paths resolve below image_root; missing/escaping paths and duplicate IDs fail early. Label-free test inputs can load but cannot be scored.
Use the command above for offline evaluation. Prediction arrays require sample_id, answer, finish_reason and status;
the example deliberately contains one correct, one abstained and one missing prediction, giving both metrics 1/3.

ANLS uses lowercase only, best reference, and normalized distance strictly below 0.5; spaces remain significant.
Project EM uses lowercase plus outer-whitespace trimming, without punctuation/internal-whitespace/number normalization.
All annotation samples remain in the denominator; failed, incomplete, UNKNOWN and missing predictions score zero.
Empty references, duplicate/unknown prediction IDs and malformed inputs fail instead of silently changing the denominator.
The policy is recorded in each report. Public-reference rules and handcrafted tests were checked; no official-server parity claim is made.

The 43 I02 tests remain covered by the current 63-test suite. For I03 manifest freezing, batch execution and recovery, see the experiment guide. A five-question training pilot completed (ANLS 0.977778, EM 0.8); this is not a representative benchmark. Monetary cost remains unestimated.
