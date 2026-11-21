# 实验运行 / Running experiments

[中文指南](../design/README.zh-CN.md) · [English guide](../design/README.en.md) · [数据与评分](../data/README.md) · [迭代交接](../ITERATIONS.md)

最新验证：[I07 完整 A/B/C 结果](VAL50-ABC-5017-RESULTS.md)。A 补跑已核验，三组 EM=0.76/0.84/0.80、ANLS=0.884762/0.920620/0.918367。新配对报告保存在独立 analysis 目录；原 B/C 报告仍关联失败 A，不作为完整对照。[冻结协议](VAL50-ABC-5017.md)及全部原始产物保留；无中途调参。

最新开发：C1 finish/crop 有界决策已实现，157 项离线测试通过，真实 C 单题正确回答并 finish（2 次请求）；[新 20 题实验](ADAPTIVE-DEV20-5016-RESULTS.md)已核验：17 finish、3 crop、43 次请求，答案全部不变，EM=0.90、ANLS=0.993889。见 [C1 命令与状态约定](ADAPTIVE-INSPECTION.md)。下方 A/B 章节保留对应迭代的历史范围和结果。

最新运行：[50 题训练集开发基线 / DEV50-5015](DEV50-5015.md)已完成并核验，ANLS=0.868、EM=0.82；见[结果与九题分析](DEV50-5015-RESULTS.md)。

B 固定区域查看及 50 题对照已核验：139 次调用，39 题完成查看、11 题定位坐标无效；最终 ANLS=0.862167、EM=0.80，未观察到净评分提升。见 [B 结果与变化分析](DEV50-5015-B-RESULTS.md)，实现、命令及状态约定见 [I04](FIXED-INSPECTION.md)。以下命令继续描述 A 基线；B 使用独立入口和状态格式。

## I03 单次基线范围

已支持小规模、顺序执行的 A 单次问答：固定清单 → 本地预检 → 模型回答 → 保存状态 → 离线评分。
A 运行器不含 B/C、并发、OCR、自动重试、自动重跑失败样本或金额估算；B 见上述独立入口。真实 DocVQA 的[五题训练集试跑](../data/PILOT-5015.md)已完成，尚无正式基准结果。
自动化测试只使用模拟模型；开发者已完成虚构图片单题、真实 DocVQA 五题试跑与 50 题开发基线调用并核验（详见交接记录）。下方带 `--execute` 的命令才会真实上传图片和问题、调用 DeepSeek 并产生费用。

## 1. 固定题目清单（纯本地）

从仓库根目录执行。先用现有虚构会议图片的日期问题做一题试跑：

```bash
uv run --locked python -m doclens.runner freeze --annotations tests/fixtures/docvqa_synthetic.json --image-root examples --sample-ids 1 --output runs/manifests/sample-i03.json
```

清单记录所选题号及顺序、问题、图片相对路径/尺寸/摘要、标注文件摘要；不保存参考答案。
输出是含 `sha256` 与 `payload` 的 JSON。文件已存在时拒绝覆盖；可直接使用已有清单或换一个输出路径。
真实数据的 image_root 规则见数据说明；冻结时当前适配器会检查标注中所有图片是否存在，只编码选中的图片。

## 2. 检查输入（纯本地）

```bash
uv run --locked python -m doclens.runner run --manifest runs/manifests/sample-i03.json --image-root examples --run-dir runs/sample-i03 --max-calls 1
```

默认是 preflight：校验全部清单输入、摘要与尺寸；不读取 `.env`、不构造模型客户端、不创建运行状态。
这一步不检查账号，也不核对已有运行的恢复兼容性。`--max-calls 1` 是整个运行最多预留 1 次模型调用，**不是 1 元或固定金额**。

## 3. 执行真实请求（会计费）

确认 `.env` 已配置、上述清单符合预期后，在同一命令后加 `--execute`：

```bash
uv run --locked python -m doclens.runner run --manifest runs/manifests/sample-i03.json --image-root examples --run-dir runs/sample-i03 --max-calls 1 --execute
```

当前清单仅题号 1，执行至多一次请求。请求参数保持 I01 设置，SDK 重试关闭。
逐题记录请求前状态、请求后状态、原始答案、finish_reason、模型/usage、请求耗时和题目处理耗时。
保存中断、输入变化或非预期异常会停止；401/403/429、连接/超时结果不明也停止后续调度。
其他已识别 API 错误记为 failed，再在预算内处理下一题；任何错误都不会自动重试同一道题。

## 4. 离线评分（不调用模型）

```bash
uv run --locked python -m doclens.runner score --run-dir runs/sample-i03 --annotations tests/fixtures/docvqa_synthetic.json
```

只对固定清单中的题目评分，以全部选中题目为分母。原标注文件必须与冻结摘要一致。
不需要图片、密钥或可用网络；失败、未运行、待核查都保留在报告中。
输出 stdout JSON，并重建 predictions.json / report.json。退出码 0 表示命令完成，不等于所有题目成功或答案正确；检查状态计数和 stop_reason。

## 运行文件

```text
runs/
├── manifests/sample-i03.json
└── sample-i03/
    ├── .lock
    ├── state.json
    ├── predictions.json
    └── report.json
```

- `state.json`：带校验摘要的权威记录；包含清单、无密钥配置、源码/依赖摘要、累计调用预留、逐题事件和模型结果。
- `predictions.json`、`report.json`：评分命令从权威记录生成的派生文件；运行继续后须重新 score 更新，不用于恢复。
- `.lock`：进程锁文件，可长期存在；由操作系统释放持有锁，不应通过删除文件解除并发限制。
- `/runs/` 已忽略，不提交到 Git；不在状态文件中保存 API key、参考答案或图片 Base64。

## 恢复与预算

```bash
uv run --locked python -m doclens.runner run --manifest runs/manifests/sample-i03.json --image-root examples --run-dir runs/sample-i03 --max-calls 1 --execute --resume
```

恢复时严格核对清单、图片、模型设置、调用上限、Python 版本和源码/依赖文件摘要。
源码摘要包含未提交改动；仅提交未改源码不会改变摘要。API key 不入摘要，更新密钥不会被记录到运行文件。
不允许借恢复修改预算、模型或代码；更改实验须另建运行并明确其为新的尝试。

所有已保存终态（completed/failed/abstained/needs_review）都跳过。
未完成请求 in_progress 恢复为 needs_review，保留已预留调用额度，不自动重发。
剩余 not_run 样本在剩余预算内继续；预算不足时停止但仍可评分。
调用次数在请求前先持久化，因此崩溃可能发生在“预留后、实际发送前”：这种情况仍保守保留额度。
这能避免自动重复发送，不能证明远端恰好执行一次，也不能据此确定是否计费。

state 使用临时文件、文件刷盘、原子替换与目录刷盘；保存失败立即停止后续请求。
同一目录只允许一个运行或评分进程，崩溃后系统自动释放锁。当前锁实现支持 macOS/Linux，不支持 Windows。
校验摘要用于检测意外编辑或损坏，不是签名或访问权限控制。检测失败时不猜测修复状态。

## 用量与限制

报告区分 `calls_reserved`、已知 token 小计、用量未知的调用数量；未知用量不能解释为零成本。
`observed_sample_latency_seconds` 汇总已记录题目处理耗时（含本地处理与保存开销）；未完成调用不补造耗时。
每条成功收到响应的记录另存模型请求耗时和实际返回的模型名。
金额暂为 null，不根据过期价格或缺失 usage 估算。当前仅硬限制请求次数与单次最大输出 token，未实现全局 token/金额上限。
状态文件每题整体原子改写，适合当前小规模实验；大规模吞吐、延迟分位数及策略配对报告后续实现。
固定清单保存源标注摘要，但获取真实数据的来源、版本和下载条件仍需记录在交接材料中。

## 测试

```bash
uv run --locked python -m unittest discover -s tests -v
```

63 项离线测试通过，其中 I03 新增 20 项，覆盖预算跨恢复保留、未知请求不重发、终态跳过、
保存前/后失败、配置/代码/图片变化、状态损坏、独占锁、全题分母及模型适配器错误分类。
测试只使用临时文件与模拟模型，不调用真实 DeepSeek。

## English reference

The developer completed one real synthetic-image request, verified on 2026-11-19: answer 2026-11-20, ANLS=EM=1.0, 359 reported tokens. This is an integration check. A subsequent [five-question DocVQA training pilot](../data/PILOT-5015.md) completed with ANLS 0.977778 and EM 0.8; neither run constitutes a representative benchmark.

I03 implements small, sequential A-baseline experiments. Use the four commands above to freeze IDs, preflight,
execute and score. `run` without `--execute` is local only. Adding `--execute` uploads the selected images/questions
and makes billable requests; the example freezes one question with a one-call cap. No model retry is enabled.

The manifest contains answer-free inputs, order and image/annotation hashes. State snapshots contain configuration
without secrets, source/dependency hashes, reserved calls, per-sample transitions, responses and usage.
Scoring selects all frozen IDs, verifies annotation identity and regenerates predictions/report files without images or an API key.
Derived reports become stale after further execution and must be regenerated.

`--resume` preserves the original cap and checks inputs, configuration, Python version and code identity.
Persisted terminal states are skipped; interrupted/in-progress requests become needs_review and are never automatically resent.
Reservations precede requests and can overcount actual sends after a crash. They do not prove provider billing or exactly-once execution.
Atomic snapshot failures stop scheduling. An OS file lock excludes simultaneous runners/scorers on macOS/Linux; Windows is unsupported.

Known token subtotals and unknown-usage counts are separate. Monetary cost remains null; only call count and per-request output tokens
are capped, not total tokens or money. Latency summarizes observed samples only. No real dataset benchmarks were run during this iteration.
All 63 offline tests pass. Adaptive tools, B/C comparisons and large-scale execution remain planned.

Localization protocol v2 is implemented; 107 offline tests pass. The 15-question diagnostic completed: all coordinates/crops were valid, but evidence coverage remains weak and re-reading gave no net score gain. See [protocol and diagnostic commands](LOCALIZATION-V2.md).

I04.2 revises only the evidence-localization prompt; 107 offline tests pass. The same 15-question diagnostic is verified: EM 11/15→12/15 with one correction, and complete crop evidence 3→8/15 by qualitative review; see [execution plan](LOCALIZATION-V2.md).

I05.1 local OCR preparation is complete. I05.2 adds optional OCR candidate selection to B; 133 offline tests and the 15-question preflight pass, with real QA results now verified: final EM 11/15, one correction and one regression, and 111,359 tokens; see [results](OCR-SELECTION-RESULTS.md). See [OCR preparation](OCR-CANDIDATES.md) and [selection commands](OCR-SELECTION.md).
