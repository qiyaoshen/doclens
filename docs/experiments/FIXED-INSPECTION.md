# I04 — 固定区域查看 / Fixed inspection B

> I08：新运行记录 `reread_acceptance_policy=reject_quote_only_v1`。重答只包含引号/空白时保留初答，状态 limited，原因 quote_only_reread_response；仍保存原响应与全部调用用量，无重试。旧记录缺字段时保持旧评分语义；旧运行不可用新源码/配置恢复，新试验必须新建目录。这是输出内容检查，不是正确性验证；纯引号作为合法答案的题目不适用。160 项离线测试通过，未新增真实实验。

[实验入口](README.md) · [交接记录](../ITERATIONS.md) · [50 题 A 基线](DEV50-5015-RESULTS.md)

2026-11-20：本地实现与 **99 项离线测试**通过；单题真实 B 的三次请求及一次裁剪完成并核验。分支 `feat/fixed-inspection`，起点 `11ebdef`（PR #6）。随后完成 [50 题 B 对照](DEV50-5015-B-RESULTS.md)：139 次调用，39 题完成查看、11 题坐标校验失败；最终 ANLS=0.862167、EM=0.80，未观察到净评分提升。

> 本页记录首轮 B（v1）及其历史执行。当前源码已切换到 [I04.1 坐标协议 v2](LOCALIZATION-V2.md)，新请求要求带声明的 0–1000 整数框；下文旧协议与旧运行路径不用于新版诊断。历史结果保持不变，不能用新版代码恢复旧运行。

## 流程与接口

正常流程：**整页初答 → 模型定位 → 本地裁剪/缩放 → 整页与局部图共同重答**。
每题正常路径三次模型调用、一次本地图像工具调用。初答完整复用 A 的提示词和参数；定位与重答分别使用固定的版本化提示词摘要。不会把参考答案、人工错误分类或人为框选区域传给模型，也不会隐式复用历史 A 响应。

| 文件 | 接口与职责 |
| --- | --- |
| `src/doclens/models/client.py` | `generate()` 保持 A 行为；`locate_region()` 请求一个 JSON 候选框；`reread_region()` 发送原问题、整页及裁剪图；共用一次请求的传输/错误处理 |
| `src/doclens/tools/crop.py` | `Region`、`parse_region()` 严格校验坐标；`crop_region()` 只处理冻结字节，返回 PreparedInput 和工具元数据 |
| `src/doclens/inspection.py` | `run_batch()`、`load_state()`、`summarize()`；B 独立 CLI、逐请求预留、原子保存及保守恢复 |
| `src/doclens/evaluation/inspection.py` | `score_run()`、`transitions()`；B 完整清单评分、自身初答到重答变化、可选 A/B 配对比较 |

A 继续使用 `python -m doclens.runner`，B 使用 `python -m doclens.inspection`。原单题 CLI 和七字段 QAResult 不变。B 本轮直接在运行器编排固定流程，尚未抽取通用 control/strategies 层；C 有界自适应循环、OCR、可视化演示仍未实现。

## 坐标及图像约定

定位响应只接受 `{"bbox": [left, top, right, bottom]}`：坐标是相对完整图像的 **0–1 小数**，原点左上。拒绝额外字段、重复键、Markdown 围栏、布尔值、非有限数、越界、空框或反向框，不自动猜测或修正模型动作。

工具将归一化框映射为原图像素，左上向下取整、右下向上取整，再增加整页宽高各 2% 的上下文边距；边距可以截到图像边界，原始非法框不能。加边距前任一边小于 16 像素即拒绝。
裁剪结果转为 RGB PNG，最多插值放大 2 倍，单边不超过 8192 像素、编码后不超过 20 MiB。放大不创造文字。EXIF 旋转图片在裁剪时明确拒绝，避免服务端显示方向与本地坐标不一致；本轮 DocVQA PNG 不受此限制影响。

整页原始字节保持不变；局部图仅在内存中生成，不写原图或 Base64 日志。工具轨迹保存原图尺寸、候选框、实际像素框、输出尺寸、图片 SHA256 和耗时，可据原图复现裁剪。候选框不是正确性证明。

## 状态、预算和恢复

B 使用独立 `inspection-v1` 校验摘要状态，位于运行目录的 `state.json`。不要用 A 的运行器恢复 B 或反向操作。

- 每题 `calls` 按 `initial → localize → reread` 保存；各阶段有独立 call_id、请求前状态、时间、响应/模型/用量、耗时或脱敏错误码。
- 每次外部请求前增加累计预留次数并原子保存，响应与最后完整答案再一起保存。保存失败立刻停止；未知请求不自动重发或退回额度。
- `max_calls` 是整个运行跨恢复的请求预留上限。初答后至少还有两次额度才开始定位，保证定位后有读取裁剪图的预算。额度 2 的单题运行只发初答、保留 1 次未使用额度并标记 limited，不冒充完成查看。
- `completed` 表示三阶段正常结束；`abstained` 表示完整最终响应为 UNKNOWN。两者都不表示答案正确。
- 定位无效、裁剪失败、预算不足、后续空响应/截断/请求失败，保留此前完整回答并标记 `limited`。完整 UNKNOWN 也可以作为拒答保留；完整最终 UNKNOWN 可以替换原答案并计零分。
- 无完整初答时，失败记为 `failed`，请求结果不明记为 `needs_review`。401/403/429 和连接结果不明停止批量调度；其他已知请求错误终止当前题，不自动重试。
- 恢复跳过所有终态。任何 `in_progress` 题整体终止，不续跑其剩余阶段：已有持久化完整答案则转 limited，否则 needs_review；调用级未完成请求标记 needs_review，本地工具中断单独记录。此保守规则可能放弃一次只完成部分步骤的查看。
- 恢复要求相同输入清单、原图、配置、Python、源码/依赖摘要及预算。源码更新后，旧 A/B 状态仍能离线评分，但不能在新源码下恢复旧运行。

汇总包含所有三阶段用量、阶段调用数、工具尝试/完成次数、未决请求数、已知 token 小计、未知用量次数和已观察题目耗时。不明调用或缺失 usage 不是免费；人民币金额保持 null。当前没有全局 token/金额硬限制。

## 单题真实验证（最多 3 次请求）

选择 DEV50 固定顺序的第一题 **30614**，与分数无关。当前机器已经完成本次真实运行，结果见下方记录；无需再次执行已有运行。新机器可用下列命令创建；已有清单不要覆盖：

```bash
uv run --locked python -m doclens.runner freeze \
  --annotations data/docvqa/annotations/train_v1.0_withQT.json \
  --image-root data/docvqa --sample-ids 30614 \
  --output runs/manifests/docvqa-inspection-smoke.json
```

预检不读 `.env`，不调用 API，也不创建运行状态。它校验整页输入，不预测模型将返回的坐标：

```bash
uv run --locked python -m doclens.inspection run \
  --manifest runs/manifests/docvqa-inspection-smoke.json \
  --image-root data/docvqa \
  --run-dir runs/docvqa-inspection-smoke --max-calls 3
```

开发者执行真实验证（上传选中图片及问题，正常路径包括局部图；会计费）：

```bash
uv run --locked python -m doclens.inspection run \
  --manifest runs/manifests/docvqa-inspection-smoke.json \
  --image-root data/docvqa \
  --run-dir runs/docvqa-inspection-smoke --max-calls 3 --execute
```

中断后在同一执行命令增加 `--resume`；不会自动重发已预留而结果不明的请求，也不会为终态 limited 题补做查看。不要删除已有运行目录以绕过恢复检查。离线评分：

```bash
uv run --locked python -m doclens.inspection score \
  --run-dir runs/docvqa-inspection-smoke \
  --annotations data/docvqa/annotations/train_v1.0_withQT.json
```

检查：是否 completed、三阶段响应/用量是否齐全、候选框是否包含相关信息、局部图尺寸及哈希、初答和重答变化。limited 是明确的未完成查看结果，应先分析原因；不代表服务端定位能力已通过验证。

## 单题真实执行记录（2026-11-20）

运行 `docvqa-inspection-smoke`，题号 30614，问题为文档底部的日期。执行开始时间约为香港时间 2026-11-20 02:46；原始记录使用 UTC。请求/返回模型三次均为 `deepseek-flash`，finish_reason 均为 stop。最终状态 completed，无失败、截断、未决请求或未知用量。

| 阶段 | 结果 | Total tokens | 模型响应记录耗时 |
| --- | --- | ---: | ---: |
| initial | `March 16, 1953` | 1046 | 1.538 s |
| localize | `{"bbox": [0.166, 0.754, 0.424, 0.783]}` | 1112 | 1.706 s |
| reread | `March 16, 1953` | 1298 | 1.455 s |

- 参考答案：`March 16, 1953`；初答与最终答案 ANLS=EM=1。纠错 0/0（不适用），误改 0/1；不是一次纠错成功案例。
- 总用量：prompt=3,419、completion=37、total=3,456 tokens；题目端到端已观察耗时 4.779202 秒。本地裁剪耗时 0.065156 秒。金额未估算，缓存计费未核账。
- 原图为 `data/docvqa/documents/qfyg0227_1.png`，1781×2272。定位候选框加边距后的像素框是 `[259,1667,792,1825)`，533×158；放大后为 1066×316。
- 目视核验：局部图完整保留底部 `Submitted March 16, 1953`，区别于正文中的 March 6/7/8 日期；位置与问题要求一致。
- 根据原图和已保存坐标离线重建的 PNG SHA256 为 `7874528e012427375bffbcd65e6f28612a33c26e7e0f290d0d2e170eaf296a89`，与执行轨迹一致。为查看结果额外导出了忽略目录内的 `runs/docvqa-inspection-smoke/review-crop.png`；运行器本身仍不自动保存裁剪图。
- 核验 state 摘要、源码/配置/提示词、标注/整页/清单摘要一致；在内存中重新生成的 predictions/report 与原文件一致。原状态、预测和报告未修改；核验没有加载真实 `.env` 或发送模型请求。
- 历史 A 在同一题也答对，记录为 1,046 tokens、题目耗时 1.867 秒。两次运行时间/缓存状态不同；B 的总 token 约为其 3.30 倍，不等于人民币费用倍数。该单题没有展示准确率收益，不能判断模型内部是否实际依赖局部图。
- 后续固定 50 题对照已完成，见 [B 结果](DEV50-5015-B-RESULTS.md)；裁剪收益仍需与不裁剪的额外重答区分。

原始执行文件 SHA256（仅标识本次核验快照）：

| 文件 | SHA256 |
| --- | --- |
| state.json | `816466311132e9023ea05865350d1c9906eaac3d4069524dbf343ecf47497a15` |
| predictions.json | `fd5029eaa46aac7d6b0a308729206d045e9d081b5d149831f28f3b36be741804` |
| report.json | `da2aeb575c37a464aabf0f0744ba00ea1d566ea71211ef0d3ba8093d8cf56a43` |

## 50 题比较（已完成并核验）

当前机器已有运行及评分，见 [结果与分析](DEV50-5015-B-RESULTS.md)；以下命令保留作复现说明，无需重复执行或覆盖现有目录。

复用 `runs/manifests/docvqa-train-dev50-5015.json`，B 使用新目录 `runs/docvqa-train-dev50-5015-b`，正常路径最多 150 次请求；不会复用先前单题验证或 A 的调用。

```bash
uv run --locked python -m doclens.inspection run \
  --manifest runs/manifests/docvqa-train-dev50-5015.json \
  --image-root data/docvqa \
  --run-dir runs/docvqa-train-dev50-5015-b --max-calls 150
```

此命令仍是预检；单题验证通过后由开发者显式添加 `--execute`。完成后：

```bash
uv run --locked python -m doclens.inspection score \
  --run-dir runs/docvqa-train-dev50-5015-b \
  --annotations data/docvqa/annotations/train_v1.0_withQT.json \
  --baseline-run runs/docvqa-train-dev50-5015
```

配对比较要求 A/B 的完整清单和顺序、模型地址与名称、初答提示词/请求设置及 Python 一致。源码摘要允许不同并分别报告，便于比较历史 A 与新增 B；模型别名和不同请求时间不保证权重或输出确定性。单题 B 清单不能直接与 50 题 A 目录配对。

## 评分数据结构

- `predictions.json` 保留评分可读的 sample_id、answer、finish_reason、status，另有 `execution_status`。评分 status 表示保留答案可如何计分，不替代执行状态。
- `inspection-report-v1` 的 ANLS/EM 与 A 使用相同字符规则，分母始终为完整清单。limited 的完整已知答案照常评分，另报执行状态；无完整答案计零分。
- 请求仍在处理中但已有持久化完整初答时，离线报告可对该已知答案计分，同时明确 execution_status=needs_review、unresolved_calls>0。未知重答本身绝不用于评分，状态文件不因 score 而更改。
- `initial` 和 `initial_to_final` 比较 B 自己的初答与最终答案；无完整初答的题不进入纠错率/误改率分母，并单列数量，完整 UNKNOWN 作为初答错误。分母为零的比率是 null。
- `paired_baseline` 独立比较 A 与 B 的全部题目，含逐题 ANLS/EM、均值差、纠正/退化题号以及 A/B 用量和耗时汇总。缺失/失败 A 答案仍按零分参与完整清单比较。不要将 A 的答案视为 B 的初答。
- report/predictions 是派生文件；恢复后应重新 score。只评分不请求模型，不加载账号，不改写 A 状态。

## 验证与限制 / Validation

99 项离线测试通过：原 63 项保留，新增 36 项覆盖坐标/像素/边距/大小/EXIF、严格 JSON、三个阶段前后的保存失败、预算跨恢复、中断不重发、工具失败、拒答与截断、答案隔离、未知用量、配对一致性和原 A 请求兼容。使用合成图和模拟 SDK 响应；不能替代服务端多图请求与定位格式验证。

已有单题与 50 题真实 B 结果，本轮未观察到净评分收益，11/50 定位不符合坐标协议；没有 OCR、通用动作循环、嵌套裁剪或演示界面。当前先建立 A/B 运行与比较能力；仅凭 A/B 改善还不能将收益全部归因于裁剪，后续可加入不裁剪的重答对照。训练集上的改进需要另用未调参的验证集确认。

English summary: B runs initial answer → localization → local crop → re-answer with both full page and crop. Each external request is durably reserved and counted, with no retry. Invalid/unfinished inspection retains the last complete answer as limited; unresolved calls remain visible. Offline scoring preserves the frozen ANLS/EM policy and separates execution status, within-B revisions and independent A/B pairing. All 99 offline tests pass. The one-question, three-call real smoke test completed: initial and final answers both March 16, 1953, ANLS=EM=1, 3,456 tokens and 4.779202 s. The reconstructed crop matches the recorded hash and contains the bottom submission date. This verifies the integration path, not an accuracy gain or causal crop benefit. The subsequent 50-question B comparison completed: 139 calls, 39 completed inspections, 11 invalid localizations, final ANLS 0.862167 and EM 0.80; no net score gain was observed. See the linked B results. A's CLI and response contract remain compatible; C/OCR/demo and held-out evaluation remain pending.
