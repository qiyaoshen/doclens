# DocLens 迭代记录与交接 / Iteration notes and handoff

[项目入口](../README.md) · [中文指南](design/README.zh-CN.md) · [English guide](design/README.en.md)

本文件记录每一轮可评审的改动、验证结果、限制与下一步。具体实现看代码，长期设计看双语指南。
每轮开发完成时更新；后续发现问题在对应条目补充修正，提交与合并状态以 Git/PR 为准。
迭代编号 I01、I02 不等于发布版本；本轮没有发布新版本，包版本仍为 `0.1.0`。

## 接手时先看 / Current handoff

- 当前迭代：**I01 — 可复用单次问答基线**，本地实现与离线验证完成。
- 开发分支：`refactor/reusable-baseline`；起点：`67fe82d`（双语指南与简化图表）。
- 2026-11-19 已核对：实现提交 [`1432b1b`](https://github.com/qiyaoshen/doclens/commit/1432b1b8a0e60d96072faf49d0a62fe6ad90afff) 已推送，远端任务分支与本地提交一致；尚未查到对应 PR，下一步补交本次状态记录后创建 PR。
- 当前能力：单张图片 + 问题 → 一次模型请求 → JSON；或纯本地 `--dry-run`。
- 下一轮建议：**I02 — DocVQA 数据契约与离线评分**；先用虚构数据验证答案隔离和指标，再接真实数据。
- 暂无真实 DocVQA 实验结果；无批量、恢复、OCR、裁剪、自适应重读或演示页面。
- 负责人：当前由 Qiyao Shen 初步开发；Yuyang Dong 的后续分工在 Issue/PR 中确认。

**English handoff:** I01 modularizes the existing baseline and adds 22 offline tests while preserving its CLI,
request settings and JSON. Implementation commit `1432b1b` was verified on the remote task branch on 2026-11-19.
No matching PR was found; commit this handoff update, push, then open a PR for review.
No new model calls or benchmark claims. Next: isolated DocVQA inputs/references and offline scoring before batch execution.

## I01 — 可复用单次问答基线（2026-11-14）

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
