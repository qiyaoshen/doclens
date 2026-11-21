# I06.1 — C1 有界自适应查看 / Bounded adaptive inspection

> I08：新运行记录 `reread_acceptance_policy=reject_quote_only_v1`。重答只包含引号/空白时保留初答，状态 limited，原因 quote_only_reread_response；仍保存原响应与全部调用用量，无重试。旧记录缺字段时保持旧评分语义；旧运行不可用新源码/配置恢复，新试验必须新建目录。这是输出内容检查，不是正确性验证；纯引号作为合法答案的题目不适用。160 项离线测试通过，未新增真实实验。

2026-11-21：PR #8 已合并至 `d3b657b`，本地 main 与 origin/main 一致且起点干净；从该提交创建 `feat/adaptive-inspection`。C1 已实现，157 项离线测试通过；单题预检 api_calls=0。开发者已执行真实单题并核验：初答日期正确、模型选择 finish，2 次调用、2,358 tokens、ANLS=EM=1；尚未提交或推送。

## 已核验的单题结果

2026-11-21 香港时间 19:28，30614 日期题初答为 `March 16, 1953`，决策返回 `{"action":"finish"}`。最终答案与初答相同，ANLS=EM=1；无工具、重答、失败、不明调用或退化。

初答 1,046 tokens，决策 1,312 tokens，总量 2,358（prompt 2,345 / completion 13），题目已记录耗时 3.168819 秒。相较只做本次初答，决策增加一次请求和 1,312 tokens；不能把提前结束理解为比 A 更便宜。

状态、源码、清单和图片校验通过，复制到临时目录离线重算 predictions/report 与保存文件一致；原始运行文件未修改。本次验证只覆盖真实 finish 分支，C 的 crop 分支目前仅由离线测试覆盖；单题满分不能证明普遍准确率或工具收益。

- state SHA256：`8d5063ff96ab603d8221a0f8246ff0d4831f8a025428a3c2a3bdeded4a14a3d8`
- predictions SHA256：`fd5029eaa46aac7d6b0a308729206d045e9d081b5d149831f28f3b36be741804`
- report SHA256：`58e6103c438cdfcacd08535febe9aa8f5f089a2d305cc41d72b29062ad278eef`

后续 [I06.2 新 20 题开发实验](ADAPTIVE-DEV20-5016.md)已完成并核验：17 finish、3 crop，43 次请求，初答和最终答案完全一致。真实 crop 分支也已覆盖；详见 [20 题结果](ADAPTIVE-DEV20-5016-RESULTS.md)。未修改 I06.1 提示词或源码。

## 本轮范围

C1 只实现一次 finish/crop 决策，不包含 OCR 决策、多轮工具循环、并发、自动修复请求、全局 token/金额上限或界面。旧 A/B 请求保持不变。B 的原始 bbox 与 OCR 变体仍可独立运行。

| 阶段 | 输入 | 输出与处理 |
| --- | --- | --- |
| initial | 整页＋原问题 | 沿用 A，保存初答；不完整响应停止 |
| decide | 整页＋原问题＋初答 | 模型输出严格 finish/crop JSON；不接收参考答案 |
| finish | 已验证结束动作 | 原样保留初答，无裁剪或第三次请求；UNKNOWN 仍为 abstained |
| crop | 已验证坐标 | 本地裁剪；成功后用原问题＋整页＋局部重答，最多一次 |
| reread | 原图＋裁剪图＋原问题 | 完整响应可替换初答；截断/空响应保留初答并记 limited |

正常路径：finish 两次请求，crop 三次请求。决策请求也计入成本，C1 不会天然比 A 便宜。finish 表示本轮不再查看，不是答案正确或已经核实的标志。

初答会进入决策，但不直接进入重答。这可能使决策受初答影响；C 与 B 不仅在是否执行工具上不同，第二阶段提示词与初答可见性也不同，不能把对比的全部差异归因于省略重读。

## 动作协议与校验

结束只接受：

```json
{"action":"finish"}
```

裁剪示例（示意坐标，不是默认区域）：

```json
{"action":"crop","coordinate_space":"normalized_1000","bbox":[100,100,800,800]}
```

只允许已知动作、确切字段、0–1000 整数坐标与正面积。禁止附带新答案、额外字段、重复 JSON 键、Markdown、越界/反向/布尔坐标。模型可以选择区域，但只能由程序校验和执行工具。

配置记录 `strategy=bounded_adaptive`、`decision_protocol=finish_or_crop_v1`、决策提示词摘要、每题最多三次调用/一次裁剪及预留规则。调用阶段为 `initial/decide/reread`。决策响应只作控制数据，永远不能覆盖问答答案。

## 预算、异常与恢复

- 初答后，剩余总额度至少两次才发送决策，为可能的重读留出空间；不够则保留初答，记 `insufficient_inspection_budget` 并停止调度。单题应设置上限 3，即使正常 finish 只用 2 次。
- 预检中的 `all_finish_calls=2*N` 是全 finish 的理论消耗，不是保证 N 题都完成所需的最小预算：保守预留规则可能阻止最后一题决策。试跑按 `3*N` 设置上限，实际只扣已预留调用。
- 无效/截断决策不重试，保留初答并记 `invalid_decision` / `invalid_decision_response`。工具失败、重答异常及预算用尽也有明确受限原因；不会强制改为另一种动作。
- 重答的完整 UNKNOWN 会成为拒答并计零分，完整但错误的重答也可能覆盖正确初答。当前只校验响应完整性，没有可靠的正确性判定器。
- 每次请求前持久化调用预留，响应保存后才进入后续阶段。保存失败即停止。401/403/429、连接/超时结果不明停止批次；不明请求不自动重发。
- 中断后 `--resume` 跳过已完成样本，把未完成样本整体终止；有完整初答则 limited，否则 needs_review。即使已保存 finish 响应但终态写入失败，也保守记中断，不补发请求。
- 恢复要求输入、配置、预算和源码相同。新的实验用新目录，不改变旧运行预算或借恢复重跑失败题。

## 单题真实链路试跑

复用已核验的 30614 日期题，只检查模型能否遵循协议和正确落盘；不是新评测样本，不用于证明泛化。清单在原 B 单题阶段已冻结，复现方式见 [B 使用说明](FIXED-INSPECTION.md)。模型可自由选择 finish 或 crop，不为了覆盖分支强制动作；两条分支已通过模拟测试。

仓库根目录预检（已通过，无账号/请求/运行目录写入）：

```bash
uv run --locked python -m doclens.adaptive run \
  --manifest runs/manifests/docvqa-inspection-smoke.json \
  --image-root data/docvqa \
  --run-dir runs/docvqa-adaptive-smoke \
  --max-calls 3
```

真实执行（上传图片与问题，会计费，最多三次请求）：

```bash
uv run --locked python -m doclens.adaptive run \
  --manifest runs/manifests/docvqa-inspection-smoke.json \
  --image-root data/docvqa \
  --run-dir runs/docvqa-adaptive-smoke \
  --max-calls 3 --execute
```

离线评分（不调用模型）：

```bash
uv run --locked python -m doclens.adaptive score \
  --run-dir runs/docvqa-adaptive-smoke \
  --annotations data/docvqa/annotations/train_v1.0_withQT.json
```

恢复时只在相同执行命令后加 `--resume`。C1 不接受 `--ocr-dir`。A 配对报告可通过 `--baseline-run` 指定同一清单和初答参数的 A 运行，不能传 B 目录。B/C 的 CLI 评分会拒绝不匹配的策略。

## 状态与报告

独立 `adaptive-v1` 状态和 `adaptive-report-v1` 报告；运行目录仍保存 `state.json`，score 重建 `predictions.json` / `report.json`，原始图像和密钥不写入状态。图像与轨迹语义沿用 B。

报告沿用全清单分母、EM/ANLS、初答→最终纠正/退化、各阶段请求/用量/耗时，并新增：

- `decision_action_counts`：合法完整决策中的 finish/crop 数量。
- `samples_without_valid_decision`：未调用、无效或不明决策的样本数。
- `fallback_reason_counts`：受限/失败样本原因。
- 每题 `decision_action` 和 `action_groups`：finish/crop/无合法决策分组后的最终评分、纠正/退化。空组分数为 null，不能解释为零准确率。

crop 动作数量不等于成功裁剪或有效证据数量；即使工具后失败，该题仍属于所选动作组。各动作组由模型选择，难度分布不同，不能把组间分数直接解释为工具因果收益。

## 实现与测试

| 文件 | 本轮职责 |
| --- | --- |
| `src/doclens/adaptive.py` | C 的 run/score 命令入口 |
| `src/doclens/adaptive_policy.py` | Decision、parse_decision、recorded_decision，协议和固定预算规则 |
| `src/doclens/models/client.py` | DECIDE_PROMPT、decide_action；沿用传输参数与 A/重答接口 |
| `src/doclens/inspection.py` | 共享 B/C 调度，配置/状态分离，动态阶段校验和完成条件 |
| `src/doclens/evaluation/inspection.py` | C 状态评分、动作分组及 A/C 配对；保留 B 报告格式 |
| `tests/regression/test_adaptive.py` | 24 项新增离线回归测试 |

157 项离线测试通过：提前结束与原样保留、三次调用/一次裁剪、严格 JSON/坐标、UNKNOWN、纠正/退化、预算跨样本与恢复、阶段落盘失败、工具中断、未知请求、源码/策略变化拒绝恢复、状态损坏、答案隔离、无账号预检、离线评分及模拟 SDK 请求内容。

四组历史实验（B50、坐标 v2 诊断、完整证据提示词诊断、OCR 诊断）复制到临时目录重算评分，predictions/report 与原文件一致。原始实验不改写，未追加模型调用。

## 后续顺序

1. 开发者执行上述单题链路试跑，核验动作、调用记录与评分。
2. 固定约 20 道新的 train 开发题，按页面排除已有试跑和 DEV50 页面；不根据答案或表现选题。先检查决策行为与错误，再决定是否接入 OCR。
3. 提示词/策略冻结后，用尚未参与调参的固定验证集做 A/B/C 对照，报告准确率与全部额外调用成本。
4. OCR 自适应分支、多轮工具循环及演示后续单独迭代；不据当前模拟测试宣称模型收益。

English summary: C1 adds one bounded finish/crop decision after the unchanged initial answer. Finish retains the initial answer (two calls); crop validates a normalized region and rereads the full image plus crop (three calls). Decision requires capacity for both itself and a possible reread. No OCR or repeated loop is implemented. Separate state/report schemas, durable reservations and conservative recovery prevent decision JSON from becoming an answer or interrupted calls from being resent. All 157 offline tests pass; four historical reports reproduce unchanged. The real smoke test is verified: correct date, finish, two calls, 2,358 tokens, ANLS=EM=1. The 20-question batch is now verified with 17 finish and 3 crop decisions; all answers remain unchanged. See the [batch results](ADAPTIVE-DEV20-5016-RESULTS.md). Use the commands above; only --execute makes billable requests.
