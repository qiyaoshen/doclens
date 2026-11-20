# DocLens 迭代记录与交接 / Iteration notes and handoff

[项目入口](../README.md) · [中文指南](design/README.zh-CN.md) · [English guide](design/README.en.md)

本文件记录每一轮可评审的改动、验证结果、限制与下一步。具体实现看代码，长期设计看双语指南。
每轮开发完成时更新；后续发现问题在对应条目补充修正，提交与合并状态以 Git/PR 为准。
迭代编号 I01、I02 不等于发布版本；本轮没有发布新版本，包版本仍为 `0.1.0`。

## 接手时先看 / Current handoff

- **最新 I04.2**：完整证据选区提示词已修订，107 项离线测试通过，15 题真实诊断已核验：45 次调用、全部裁剪成功；初答→最终 EM 11/15→12/15，纠正 14568，零 EM 退化。完整局部证据 8/15（上轮 3/15），仍有 4 个不完整框、3 个错区。仅定位提示词变化，坐标协议仍 v2；新目录 `runs/docvqa-evidence-prompt-diag15`、最多 45 次请求。见 [I04.2 执行方案](experiments/LOCALIZATION-V2.md)。

- **上一轮 I04.1**：坐标协议 v2 已实现，107 项离线测试通过；15 题真实诊断已核验：45 次调用，15/15 坐标与裁剪通过（含原 11 道失败题）；14 completed、1 abstained。完整局部证据仅 3 题，其余存在截断/错区。见 [协议、诊断与命令](experiments/LOCALIZATION-V2.md)。旧 50 题结果保持不变，不能在新代码下恢复旧运行。

- I03.2 已通过 [PR #6](https://github.com/qiyaoshen/doclens/pull/6) 合并至 `11ebdef`；GitHub 合并记录与本地 main 一致，起始工作区干净。
- 当前任务：**I04 — B 固定区域查看与对照评分**；分支 `feat/fixed-inspection`，起点 `11ebdef`。本地实现和 99 项离线测试通过，尚未提交。
- 已实现：初答 → 模型定位 → 严格校验/裁剪 → 整页与局部共同重答；三阶段逐请求记账、预算、原子保存、保守恢复，以及 B 自身修正率和独立 A/B 配对报告。
- B 单题真实运行已核验：题号 30614，三次请求和一次裁剪全部完成；初答/重答均为 March 16, 1953，ANLS=EM=1；3,456 tokens、4.779202 秒。定位与原图底部日期一致；本题初答已正确，无纠错收益结论。
- 50 题 B 已核验：139 次调用、157,874 tokens，39 题完成查看、11 题坐标校验失败保留初答；初答→最终 ANLS 0.869667→0.862167、EM 0.82→0.80，EM 纠正 0/9、退化 1/41，另有一题 ANLS 部分改善。详见 [B 结果](experiments/DEV50-5015-B-RESULTS.md)。
- 下一步：保留本轮 B 候选基线，评估 OCR/版面候选区域作为独立变体；随后安排更广范围验证。当前没有净评分收益；不把历史 A→B 的初答波动算作裁剪纠错。
- 历史 A 开发基线：50/50 完成，ANLS=0.868、EM=0.82、50,788 tokens；完整结果保持原样，见 [DEV50](experiments/DEV50-5015-RESULTS.md)。源码变化后可离线评分旧状态，但不可在新源码下恢复旧运行。

**English handoff:** PR #6 merged at `11ebdef`. I04 is implemented locally on `feat/fixed-inspection`, with 99 offline tests passing. B has initial/localize/crop/reread, per-request persistence/budgeting, conservative recovery, retained-answer scoring and A/B pairing. The real smoke test for question 30614 completed and was verified: both answers match, 3 calls, 3,456 tokens, 4.779202 s. The crop correctly contains the bottom date and reproduces the saved hash. There is no accuracy-gain evidence from this already-correct case. See [fixed inspection](experiments/FIXED-INSPECTION.md). The subsequent 50-question B comparison completed and was verified: 139 calls, 157,874 tokens, 39 completed inspections and 11 invalid-coordinate fallbacks. Final ANLS 0.862167 / EM 0.80 versus initial 0.869667 / 0.82; no net gain. See [B results](experiments/DEV50-5015-B-RESULTS.md). I04.1 now implements an explicit normalized_1000 protocol with 107 offline tests passing; the 15-question real diagnostic is verified: 45 calls, all coordinates/crops valid, 14 completed and one abstention. Initial→final EM 11/15→10/15; qualitative review finds complete target evidence in only 3 crops. I04.2 now revises only the localization prompt; 107 tests and the same 15-question preflight pass. The real diagnostic now completed: 45 calls, 59,265 tokens, initial→final EM 11/15→12/15, one correction and no EM regressions. Complete crop evidence improved 3→8/15, with remaining wrong/partial regions. Next: evaluate OCR/layout candidates as a separate variant. Changes are not yet committed.

## I04.2 — 完整证据选区提示词（2026-11-20，真实诊断已核验）

- 仅修订定位提示词：目标实体/行、标题阅读顺序、完整标签与值、句段及换行覆盖。不包含题号或参考答案。
- 坐标协议、初答/重答、裁剪、预算和评分不变；配置对比仅 localization_prompt_hash 变化。107 项离线测试通过，同一 15 题预检无 API 调用。
- 使用新目录 `runs/docvqa-evidence-prompt-diag15`，实际 45 次调用、59,265 tokens，15 题全部完成，无拒答/未知请求。初答→最终 ANLS 0.777778→0.886111、EM 11/15→12/15；14568 纠正、零 EM 退化。历史产物保留。
- 执行命令、版本摘要与评测方案见 [实验文档 I04.2](experiments/LOCALIZATION-V2.md)。全部裁剪重建及评分核验一致；完整证据 8、不完整 4、错区 3（定性审阅）。平均框面积 3.78%，最大 10.98%；完整证据和评分有所改善，但仍需评估 OCR/版面候选区域及未调参数据。分析未追加调用或修改代码。

## I04.1 — 明示定位坐标协议（2026-11-20，本地完成，真实诊断已核验）

- 新请求声明 normalized_1000，bbox 为 0–1000 整数；校验后转为内部 0–1。旧格式解析单独保留，不猜测或重算旧失败结果。
- 新协议标识纳入配置摘要；初答/重答、评分、裁剪边距和三调用预算逻辑不变，无自动修复请求。
- 新增 8 项测试，全部 107 项离线测试通过。旧 50 题 B 在内存重算评分一致，原始产物摘要未变。
- 准备 15 题诊断清单并预检：旧 11 道坐标失败题与 4 道证据检查题，有意选择，仅作开发诊断。实际 45 次请求、54,494 tokens，15 次定位及裁剪通过，无失败或未知请求；1 次重答为 UNKNOWN。
- 交接与完整执行命令见 [I04.1](experiments/LOCALIZATION-V2.md)。本次实测坐标格式改善，但逐一查看 15 张裁剪，完整证据 3 题、不完整 7 题、错区 5 题（定性检查，非官方定位指标）；初答→最终 ANLS 0.777778→0.763889、EM 11/15→10/15。原始状态/评分摘要、源码/配置与全部裁剪已核验；本轮分析无新增调用或代码更改。

## I04 — 固定区域查看与配对评分（2026-11-20，本地完成）

- 新增 `tools/crop.py`：0–1 候选框严格 JSON 解析、像素映射、2% 边距、最多 2 倍插值放大、尺寸/大小限制及工具轨迹；原图不变，不输出 Base64 日志。
- `models/client.py` 共用传输处理，保留 A 原请求与响应格式；新增定位和整页+局部重答。无新依赖，无参数升级。
- 新增 `inspection.py`：B 的 run/score CLI，独立 inspection-v1 状态、三阶段逐请求预留与持久化、limited 回退及未知请求不重发。固定编排尚未抽象为通用 agent 控制器。
- 新增 `evaluation/inspection.py`：以完整清单计分、执行状态与评分状态分开、B 自身初答/最终变化，以及独立 A/B 逐题比较；历史 A 状态不修改。
- 新增 36 项离线测试，合计 **99 项通过**。覆盖严格坐标、裁剪像素、工具中断、所有阶段请求前/后保存失败、调用预算、已知答案保留、未知用量、答案隔离、配对兼容性和原基线回归。
- 本地验证：完整离线测试；原 baseline dry-run；B 单题清单预检 api_calls=0。题号 30614 按 DEV50 固定顺序取第一题，不按分数挑选。测试与预检不读取真实 `.env`、不调用模型。
- 真实验证：题号 30614 的初答、定位 JSON、整页+局部重答均正常；初答和最终答案均正确。总用量 3,456 tokens，耗时 4.779202 秒。原图与局部图已目视核对，离线重建局部图摘要一致，内存重算评分与保存文件一致；核验没有追加调用。
- 批量真实验证：50 题 B 使用 139 次请求，模型均正常返回；11 次定位均因坐标超出 0–1 范围而保留初答，39 个裁剪可按摘要复现。全量评分与保存报告一致；最终 ANLS=0.862167、EM=0.80；B 自身 0 次 EM 纠正、1 次 EM 退化及 1 次 ANLS 部分改善。关键变化与原图/裁剪已核查，详见 [B 结果](experiments/DEV50-5015-B-RESULTS.md)。本轮只更新结果文档，没有追加请求或修改推理/评分代码。
- 限制：批量结果没有显示净评分收益，22% 定位违反坐标协议；EXIF 旋转图片裁剪时拒绝；运行器不自动落盘局部图，本次仅为审阅手动复现到忽略目录。无 OCR/C 自适应循环/演示；全局 token 和金额不是硬上限。
- 文档：[I04 使用与状态约定](experiments/FIXED-INSPECTION.md)；已同步双语指南和实验入口。已补充单题与 50 题真实结果及后续诊断方向，不能以 mock 结果宣称准确率提升。

## I03.2 — 50 题开发基线与错误分析（2026-11-19）

- 范围：复用现有 A 单次问答和批量运行器，不修改提示词、模型参数、评分逻辑或依赖。
- 新增可提交的 `docs/experiments/dev50-5015.selection.json`：标注摘要、排除页面、种子、Python 版本、有序题号和清单摘要；无问题正文、参考答案或密钥。
- 新增 `docs/experiments/DEV50-5015.md`：复现算法、数据范围、执行/恢复/评分命令、调用预算和逐题错误分析约定。原始数据及运行产物仍位于被忽略的目录。
- 验证：50 题/50 张不同页面，排除试跑页面；倒序源记录后抽样结果不变；参考答案存在；50 张图片解码/限制检查通过；CLI 预检 api_calls=0；63 项离线测试通过。
- 限制：按页面覆盖抽样，不是均匀题目抽样；只用于 train 开发，不使用 val 调参。50 次是调用上限，不是金额或全局 token 上限。50 次请求已全部正常完成，无拒答、截断或待核查状态。
- 真实结果：ANLS=0.868、EM=0.82（41/50）；6 题 ANLS=0、3 题部分分。prompt=50,519、completion=269、total=50,788 tokens；无未知用量。平均题目耗时 1.65682 秒，最大 2.139 秒，合计 82.841 秒（不等于整条命令墙钟耗时）；金额未估算。
- 核验：state、清单、全部图片、标注和源码摘要一致，保存预测与内存重新评分一致；全部 9 道非精确匹配题已查看原图。3 道格式/范围差异、4 道明确标题/数值错误、2 道问题或参考范围歧义；不以人工分类替换原评分。详见新增 `docs/experiments/DEV50-5015-RESULTS.md`。
- 本次核验与文档更新无额外模型调用，不改源码、提示词、参考答案、预测或评分规则。
- 已通过 PR #6 合并至 `11ebdef`。下一步进入 I04 固定区域查看；后续 B/C 在全部相同 50 题上配对比较，记录纠正与退化，定位和重答均计入调用成本。

## I03.1 — 真实数据开发试跑（2026-11-19）

- 范围：原版单页 DocVQA 的 train 划分，5 题工程试跑；不调参或运行保留验证集。
- 获取入口：[DocVQA 官方下载说明](https://site.docvqa.org/datasets/docvqa)，进入其 RRC 链接并使用 Single Document Visual Question Answering 分类；需要训练图片和问答标注，不需要附带 OCR 结果。
- 数据来源、实际文件名、版本、大小及 SHA256 已记录于 [PILOT-5015](data/PILOT-5015.md)，2026-11-19 完成核验；未取得官方全包摘要，不宣称镜像与官方字节完全一致。
- 实际抽样规则：按图片相对路径分组，排序后用固定随机种子 5015 选 5 张不同页面；每页按题号排序后随机选 1 题。不依据答案或模型表现挑题。
- 这是按页面覆盖抽样的开发试跑，不是均匀题目抽样或正式准确率估计；记录最终题号、抽样种子与 Python 版本。
- 无效标注、缺失图片或超限输入应报告并停止，不静默换题。核对清单后设置总调用上限 5，每题一次，无自动重试。
- 当前状态：完整解压、标注对应检查、五题目视核对与预检通过；开发者已执行 5 次真实请求，均 completed、finish_reason=stop。
- 结果：ANLS=0.977778、EM=0.8；prompt=5,243、completion=25、total=5,268 tokens，无未知用量。平均题目耗时 1.6522 秒，最大 2.195 秒；未估算金额。
- 逐题核验：42788 输出 `$7,150.00`，最近参考为 `7,150.00`；原图金额和美元符号可见。ANLS=8/9、EM=0 属格式差异，其余四题均满分。未修改评分规则、标注或预测。
- 核验 state 校验摘要、清单、图片/标注/源码摘要、预测文件与离线重算报告均一致；核验未调用模型。原始图片/标注未修改，完整数据与运行产物继续忽略；本轮只更新数据来源及结果文档。
- 限制：仅 5 道 train 开发题，不能推断全量准确率；无裁剪、OCR 或 agent 策略效果结论。已通过 PR #5 合并至 `a01bcf6`。

## I03 — 固定清单与顺序批量基线（2026-11-19）

已通过 [PR #4](https://github.com/qiyaoshen/doclens/pull/4) 合并至 `aaaef81`。以下保留该迭代实现与验证记录。

### 本轮变化

| 模块 | 改动 |
| --- | --- |
| data/manifest.py | 显式选择题号/顺序，固定问题、图片尺寸/摘要、源标注摘要；无参考答案；请求前复查图片 |
| storage.py | 临时写入、刷盘、原子替换、内容摘要和 macOS/Linux 进程锁 |
| runner.py | freeze/run/score；默认预检；显式 --execute 才请求模型；逐题预留额度、保存前后状态，恢复跳过终态与不明请求 |
| 模型错误 | ModelRequestError 新增 HTTP 状态码与结果不明标记；原单题错误文字、请求参数与 JSON 保持兼容 |
| 评分与汇总 | 按冻结清单评分；重建 predictions/report；记录已知 token 小计、未知用量次数、已观察耗时与停止原因 |
| 文档 | 更新双语指南及实验运行说明，记录 I02 与 I03 尚未提交的状态 |

### 验证

```bash
uv run --locked python -m unittest discover -s tests -v
git diff --check
```

- **63 项离线测试通过**：I01 22 项、I02 21 项、I03 20 项。
- 新增覆盖：调用上限跨恢复保留、未知请求不重发、终态跳过、图片/配置/代码变更拒绝恢复、状态损坏、并发锁。
- 验证请求前保存失败时没有调用，请求后保存失败时不运行下一题，恢复时不重发未持久化响应的题。
- 验证真实模型适配器对模拟 SDK 连接错误的分类；未使用真实密钥、未产生 API 费用。
- 评分仅统计选中清单的全部题目，不需要图片或账号；原 I01/I02 行为回归通过。

### 开发者真实试跑核验（2026-11-19）

- 运行：`sample-i03`，虚构会议通知图片，问题为会议日期，清单仅题号 1。
- 官方 DeepSeek endpoint；请求/返回模型均为 `deepseek-flash`；一次预留调用，一条完成响应，无自动重试。
- 答案 `2026-11-20`，finish_reason=`stop`；ANLS=1.0、EM=1.0，分母为 1。
- 返回用量：prompt=353、completion=6、total=359 tokens，其中 prompt cache hit=128、miss=225。
- 记录请求耗时与题目处理耗时均为 1.043 秒；金额未估算，未核对平台账单。
- 核验 state 校验摘要、冻结清单、图片/源标注/源码摘要、预测文件和重新计算的报告均一致。
- 核验过程未加载真实账号配置、未重复请求；完整运行文件仍位于忽略的 `/runs/` 下，不提交 Git。
- 这证明一次真实请求、落盘和评分流程已跑通，不代表真实 DocVQA 数据集的准确率。

### 限制与交接

1. 当前仅小规模顺序基线，尚无并发、工具调用或策略配对报告。状态文件逐题整体改写。
2. 硬限制调用预留次数和单次最大输出 token；不限制全局 token 或人民币金额。缺失用量保留未知，金额为 null。
3. in_progress 恢复为 needs_review，已预留额度不回退；不明请求可能实际尚未发送，也可能已经计费，需人工核查。
4. 恢复必须使用相同清单、图片、模型/预算、Python 与源码/依赖摘要。改变预算或代码需明确另开新实验，不自动重跑失败样本。
5. `.lock` 文件可保留，锁由操作系统管理；目前支持 macOS/Linux。派生报告可能在续跑后过期，须重新 score。
6. 单题虚构图片的真实调用已核验，真实 DocVQA 数据尚未验证；该结果不属于数据集基准实验。

## I02 — DocVQA 数据契约与离线评分（2026-11-19）

本迭代已随 I03 通过 PR #4 一并合并。以下为 I02 完成时的范围与限制，最新状态见上文。

### 本轮改了什么

| 部分 | 变化与目的 |
| --- | --- |
| 数据适配 | `data/docvqa.py` 从原版单页 JSON 分别构造 QASample/QAInput 和 ReferenceRecord，模型不接收 answers |
| 指标 | `evaluation/metrics.py` 实现字符编辑距离、严格 0.5 阈值 ANLS、独立规范化规则 EM，多参考取最佳匹配 |
| 报告 | `evaluation/report.py` 对齐全部参考编号，输出总分、状态计数及逐题分数；缺失、失败、截断、拒答不会从分母消失 |
| 离线入口 | `python -m doclens.evaluation` 读取标注和已有预测，无需密钥，不调用模型 |
| 测试数据 | fixtures 增加人工构造的 3 题标注和 2 条预测，复用虚构会议图片；不是实际 DocVQA 数据 |
| 文档与仓库 | 新增数据/评分说明，同步双语指南；忽略根目录 data/、runs/，避免提交真实数据与运行输出 |

没有修改 I01 的单次问答命令、JSON 或付费请求设置；未增加依赖、未修改图表。
原版 DocVQA 格式、论文指标用途和公开参考实现已查阅，链接与精确口径见[数据说明](data/README.md)。
ANLS 的公开参考采用 lower-only 和距离严格小于 0.5；EM 本项目采用 lower+strip。
尚未与 RRC 官方服务器对跑，不宣称官方排行榜一致性认证。

### 验证结果

```bash
uv run --locked python -m unittest discover -s tests -v
uv run --locked python -m doclens.evaluation --annotations tests/fixtures/docvqa_synthetic.json --predictions tests/fixtures/predictions_synthetic.json
git diff --check
```

- **43 项测试通过**：保留 I01 的 22 项，新增 21 项（数据边界 8、指标 5、评测回归 8）。
- 模拟请求验证修改/移除参考答案不会改变推理输入或请求；离线命令不读取真实配置、不调用 API。
- 评分样例结果：3 题、2 条预测，completed=1、abstained=1、not_run=1；ANLS=EM=1/3。
- 阈值等于 0.5、Unicode 编辑距离、空值、多答案、路径穿越/符号链接、重复/未知编号和全题分母均有测试。
- 以上仅验证实现；没有重新进行真实连接测试，没有真实数据集准确率或成本结果。

### 限制与下一步

1. 标注文件的全部题目作为本轮分母；冻结清单、哈希与配置/数据版本自动持久化留到 I03。
2. 本轮只支持原版单页 DocVQA JSON，不支持多页版、2026 新竞赛、Parquet 或自动下载。
3. 参考答案缺失时输入仍可用于推理，但不能离线评分；真实下载/版本核对尚待执行。
4. 分数输入是 DocLens 内部预测格式；不是竞赛提交文件。无自动结果保存、成本汇总、策略对比或修正率。
5. UNKNOWN 被定义为项目拒答标记并计零；单次基线的截断/空响应在评分中判 failed，不依赖旧 CLI 的退出码。
6. 下一轮先制定固定子集与运行预算，再开发批量和恢复；需要真实数据时按数据说明获取并记录来源/校验值。

## I01 — 可复用单次问答基线（2026-11-14）

已通过 [PR #3](https://github.com/qiyaoshen/doclens/pull/3) 合并至 `8a68c92`。以下保留该迭代当时的范围和限制，后续进展见 I02。

### 本轮改了什么

| 部分 | 变化与目的 |
| --- | --- |
| 原命令入口 | `baseline.py` 改为兼容入口，原有运行方式继续可用 |
| 本地输入 | `tools/image.py` 校验并编码原图；`service.prepare_input()` 检查问题和图片，供 dry-run 与问答共用 |
| 模型配置 | `config.py` 集中读取 `.env`、保留环境变量优先、校验官方地址；密钥不显示在配置 repr 中 |
| 问答执行 | `service.answer_question()` 调用 `models/client.py`；模型适配器管理一次请求、计时和响应归一化 |
| 数据契约 | `types.py` 明确原始输入、准备后输入和结果，推理输入不含参考答案 |
| 输出与错误 | `cli.py` 处理参数、stdout JSON、stderr 提示与退出码；服务可由未来批处理直接复用 |
| 安装方式 | 增加 src 包配置和可选 `doclens` 命令；uv 锁文件只把本项目从 virtual 改为 editable，未升级运行依赖 |
| 自动化检查 | `tests/unit/` 与 `tests/regression/` 使用标准库 unittest；不新增测试框架依赖 |
| 文档 | 更新双语指南的实际状态、目录、接口和测试命令；本文件作为持续交接入口 |

保留原提示词、原图字节、60 秒超时、零自动重试、`thinking=disabled`、`max_tokens=256`、`detail=high`。
保留 JSON 七个顶层字段和历史退出行为。没有创建未来功能的空模块，也没有改动图表或历史响应样例。

### 验证与结果

环境：macOS、Python 3.12.14、uv 0.12.9。

```bash
uv sync --locked
uv run --locked python -m unittest discover -s tests -v
uv run --locked python baseline.py --image examples/sample_document.png --question "What is the meeting date?" --dry-run
uv run --locked doclens --image examples/sample_document.png --question "What is the meeting date?" --dry-run
git diff --check
```

- 22 项离线测试通过：11 项输入/配置单元测试 + 11 项基线回归测试。
- 验证正常输出与历史 JSON 相同；计时和模型响应由 mock 固定，**不是重新调用真实模型得到的答案**。
- 覆盖无效输入、配置错误、HTTP/连接错误、空 choices、空答案、截断、缺失 usage、禁止自动重试。
- dry-run 验证不读取配置、不构造 API 客户端；新旧入口均可在不同工作目录下使用绝对图片路径。
- 本轮不读取真实 `.env`，不产生模型调用费用。真实模型的效果和可用性留待后续手动、有预算的试跑。

### 已知限制与交接注意事项

1. 空答案或非 `stop` 仍只警告并返回退出码 0，这是为了保持旧基线兼容；下一轮评测须显式分类，不能仅依赖退出码判成功。
2. 当前数据类型是基线的最小子集；指南中的 sample_id、哈希、执行状态、轨迹等仍是目标结构。
3. 默认 `.env` 路径支持源码仓库的 editable 安装。其他调用者应显式指定路径；尚不支持独立 wheel 的自动配置发现。
4. `.env` 加载会补充进程环境，不是多账号切换机制。不得将配置对象、密钥或图片 Base64 写入日志或提交仓库。
5. 尚无 CI 自动运行；每次提交前在本机执行上述测试。新同学拉取后先 `uv sync --locked`，PyCharm 使用 `.venv/bin/python`。

### 下一轮可评审范围

建议将原设计中的“数据、批量、恢复、评分”拆为更小的迭代：

| 迭代 | 范围 | 验收重点 |
| --- | --- | --- |
| I02 | DocVQA 数据契约/适配、标准答案隔离、ANLS/EM 离线评分 | 先固定数据格式和指标口径；不把答案传入推理；用确定性样例检查边界 |
| I03 | 固定清单、基线批量执行、结果保存与恢复、调用预算 | 固定输入可复现；中断不盲目重发；失败样本仍进入汇总 |
| I04 | B 固定区域查看与对照结果 | 定位、裁剪、重答的调用与耗时全部计入 |
| I05 | C 有界工具循环，再加入 OCR | 动作校验、次数/预算上限、终止与退化行为明确 |
| I06 | 演示、冻结实验与课程报告 | 可展示证据区域和轨迹，报告准确率、成本与限制 |

这是后续任务拆分，不表示已完成或已分配给某位成员。

## 既有里程碑

- `11ebdef` / [PR #6](https://github.com/qiyaoshen/doclens/pull/6)：50 题训练基线及逐题错误分析，ANLS=0.868、EM=0.82。

- `a01bcf6` / [PR #5](https://github.com/qiyaoshen/doclens/pull/5)：真实 DocVQA 数据来源与五题试跑结果，ANLS=0.977778、EM=0.8。

- `aaaef81` / [PR #4](https://github.com/qiyaoshen/doclens/pull/4)：I02 数据与评分、I03 固定清单与批量恢复，63 项离线测试。

- `8a68c92` / [PR #3](https://github.com/qiyaoshen/doclens/pull/3)：I01 模块化基线与 22 项离线测试。

- `e5daf3e` / [PR #1](https://github.com/qiyaoshen/doclens/pull/1)：初始单次问答基线；历史连接样例保存在 `examples/`。
- `67fe82d` / [PR #2](https://github.com/qiyaoshen/doclens/pull/2)：双语使用/设计指南、可编辑图表与 PNG、根目录导航。

## 后续条目模板

每轮在“接手时先看”后添加最新条目，保留历史记录：

- **编号、主题、日期**：Ixx — 一句话说明目的。
- **起点与范围**：基准提交、任务分支、本轮包含哪些能力。
- **改动摘要**：按模块说明改了什么、为什么；无需粘贴详细代码。
- **验证**：实际执行的命令、结果；区分离线 mock、真实 API 和数据集评测。
- **限制与下一步**：尚未解决的问题、兼容性变化、下一项可独立评审的任务。
- **交接状态**：谁接手、是否待评审；提交/PR 链接在产生后补充，不预填。
