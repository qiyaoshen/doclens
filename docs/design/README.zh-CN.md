# DocLens 使用指南与架构设计

> I08：新 B/C 运行拒绝仅含引号的重答并保留初答，记录 limited；历史记录仍按旧规则评分。160 项离线测试通过，无新真实实验。该规则不验证事实，且不支持以纯引号作为有效重答。详见[交接记录](../ITERATIONS.md)。

> I07：A 补跑完成，50 题 A/B/C 完整结果已核验：EM=0.76/0.84/0.80，ANLS=0.884762/0.920620/0.918367。独立初答差异不等于工具收益，原失败 A 保留。见[完整结果与限制](../experiments/VAL50-ABC-5017-RESULTS.md)。

> I06.1：C1 初答后的一次 finish/crop 决策已实现，最多三次请求、一次裁剪；157 项离线测试通过，真实单题已正确回答并 finish（2 次请求）；[新 20 题结果](../experiments/ADAPTIVE-DEV20-5016-RESULTS.md)已核验：17 finish、3 crop，答案不变，EM=0.90、ANLS=0.993889。OCR 自适应分支与多轮循环仍待实现。见 [C1 使用说明](../experiments/ADAPTIVE-INSPECTION.md)。




[English](README.en.md) · [可编辑图表（中文，三页）](doclens.zh-CN.drawio) · [英文图表](doclens.en.drawio)

阅读导航：[需求](#项目目标与需求) · [功能状态](#功能状态) · [快速开始](#快速开始) · [运行示例](#完整运行示例) · [架构](#模块职责与边界) · [当前目录](#当前目录结构) · [常见问题](#常见问题) · [协作](#团队与协作)

## 状态与阅读方式

本文件包含**当前使用指南与目标设计**。当前实现对应 [I03 迭代记录与交接](../ITERATIONS.md)：
单图、单请求问答已拆为 `src/doclens/` 可复用模块，保留 `baseline.py` 入口；已加入离线单元与回归测试。
保留初始连接样例；I03 已由开发者完成一次虚构图片真实调用，保存与评分核验通过，详见交接记录。
I02 已加入原版单页 DocVQA 适配、答案隔离及离线 ANLS/EM 汇总；[数据与评分说明](../data/README.md)。
I03 已加入固定清单、小规模顺序批量基线、调用上限、原子状态保存/恢复和清单评分，见[实验运行说明](../experiments/README.md)。
[B 固定区域查看](../experiments/FIXED-INSPECTION.md)已实现并通过离线测试，单题与 [50 题 B 对照](../experiments/DEV50-5015-B-RESULTS.md)已核验（ANLS=0.862167、EM=0.80；39 题完成查看、11 题坐标校验失败，未见净评分提升）；本地 OCR 与可选候选选择已实现；C1 有界决策已实现；OCR 自适应分支、多轮循环及演示未实现。已完成五题试跑及[50 题训练集开发基线](../experiments/DEV50-5015-RESULTS.md)（ANLS=0.868、EM=0.82），保留验证集 A/B/C 完整结果及 A 补跑说明见上方 I07。

在 draw.io / diagrams.net 中打开对应 `.drawio` 文件，使用底部页签切换：
1. 核心架构；
2. 三种问答策略：主流程；
3. 批量实验与离线评测：主流程。

下方三张 PNG 可直接在 README 中查看，点击图片可查看原始分辨率。
可编辑源文件仍为顶部链接中的 `.drawio`；修改源图后请同步重新导出 PNG。

矩形表示模块或处理，菱形表示运行时条件，圆柱表示数据记录。
蓝色为处理、黄色为判断/控制、橙色为工具、紫色为数据、红色为异常/受限、
绿色为完成结果、灰色为外部服务。交叉处的小弧线表示跨线，**不是连接点**。
架构图表示主要依赖和数据传递，双向线合并表示请求与返回。
图②按 A/B/C 分列，仅展示主流程和 C 的工具循环；每次运行只选择一种策略。
输入校验、预算控制、异常退出和日志记录在下文说明，不再逐一画成节点。

## 项目目标与需求

DocLens 面向需要从单页文档中获取信息的使用者，以及比较文档问答方法的开发者。
用户给出一张文档图片和自然语言问题，系统返回简短答案；后续版本还将展示候选依据区域与执行轨迹。
例如，面对会议通知图片，用户询问“会议日期是什么？”，系统从文档中找到日期并回答，
无需用户自己逐段寻找。项目不限定为收据或报销单，也不承诺对答案作业务审核。

研究目标是比较单次回答、固定区域查看和自适应工具调用，判断追加查看能否在合理的耗时和成本下改善回答。
工程目标是完成一个可复现、可评测、可演示的文档问答项目。准确率提升是待验证的假设，负面结果也应如实报告。

| 项目需求 | 验收方式 | 所属阶段 |
| --- | --- | --- |
| 单图问答 | 给定有效图片和非空问题，发出一次模型请求，输出答案及请求元数据 | 当前基线 |
| 本地输入检查 | `--dry-run` 校验样例成功；无效格式、超限文件或空问题在请求前被拒绝 | 当前基线 |
| 三种策略可比较 | 同一固定样本清单与模型设置下运行 A/B/C，记录所有额外调用与状态 | 后续实现 |
| 自适应查看可追踪 | 能查看工具动作、原图区域、观察及终止原因；不超过配置预算 | 后续实现 |
| 评测可复现 | 标准答案与推理隔离；保存配置、清单、逐题结果，并输出准确率与成本指标 | 后续实现 |
| 结果可解释地展示 | 展示问题、答案、候选区域和轨迹；缺乏依据或执行受限时显示明确状态 | 后续实现 |

验收强调流程正确与结果可追踪，目前没有预设必须达到的 ANLS 提升或成本下降幅度。
初始范围是单页文档图片；PDF 直接输入、多页/跨文档推理、模型训练和业务审批均不在当前范围。

## 功能状态

| 功能 | 当前状态 |
| --- | --- |
| JPEG / PNG / WebP 单图输入与非空问题校验 | 已实现 |
| 文件大小和尺寸限制、`--dry-run` 本地检查 | 已实现 |
| DeepSeek 官方接口单次问答 | 已实现；初始连接与 I03 单题真实运行均已验证 |
| 答案、模型、结束原因、耗时和用量 JSON 输出 | 已实现，输出到终端 |
| 自动保存结果、批量调度与中断恢复 | 已有单次基线顺序运行、调用次数上限与保守恢复；并发及全局 token/金额上限待实现 |
| 区域定位、裁剪/缩放与 OCR | 定位、严格框校验和裁剪/缩放已实现，单题真实链路通过；本地 OCR 与可选候选选择已实现 |
| B 固定查看与 C 自适应工具循环 | B 已实现；C1 一次 finish/crop 决策与预算/恢复已实现，多轮循环待实现 |
| DocVQA 数据准备、ANLS/EM 评分与对比报告 | 已有 JSON 适配、答案隔离和单次基线离线评分；固定清单已实现；真实数据 50 题开发基线及逐题分析已核验；B 自身修正率和 A/B 配对报告已实现；50 题 B 对照已核验，未见净评分提升；保留验证集 A/B/C 已核验，含 A 补跑与独立初答差异说明 |
| 候选区域和执行轨迹可视化演示 | 待实现 |
| 自动化单元测试和回归测试套件 | 157 项离线测试通过，含 C 决策、OCR 候选选择、坐标/工具、逐调用恢复和配对评分测试 |

当前输入上限为 **20 MiB（含）**、单边 **8192 像素（含）**。校验针对文件内容而非扩展名。
当前程序读取单页图片，不接受 PDF 或多页文档；可选本地 OCR 准备使用 Tesseract，单次基线仍直接读取图片。

## 快速开始

以下以 macOS 终端为例；已有本地仓库时直接进入仓库目录，跳过克隆。
已验证的本机 Python 版本为 3.12.14；`.python-version` 选择 3.12 系列，依赖精确版本由 `uv.lock` 管理。
基线使用云端模型，本地不需要 GPU。

### 1. 准备 Git 与 uv

先执行 `git --version` 确认 Git 可用。如果还没有 uv，可使用其
[官方安装方式](https://docs.astral.sh/uv/getting-started/installation/)：

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

安装后重新打开终端，再运行 `uv --version`。这些是首次配置操作，无需每次启动项目都执行。

### 2. 克隆仓库并安装依赖

仓库为私有，需要先获得访问权限；以下克隆方式要求本机已配置 GitHub SSH 认证。

```bash
git clone git@github.com:qiyaoshen/doclens.git
cd doclens
uv sync --locked
```

`uv sync --locked` 按锁文件同步环境，配置与锁文件不一致时会报错而不是自动改写锁文件。
该命令也会以 editable 模式安装 `src/doclens/`，源码修改无需重复安装；入口或依赖变更后需重新同步。
首次运行可能需要下载 Python 与依赖；详见 [uv 的锁定与同步说明](https://docs.astral.sh/uv/concepts/projects/sync/)。
在 PyCharm 中选择仓库内的 `.venv/bin/python`，工作目录设为仓库根目录。

### 3. 先完成本地检查

此命令不需要 API key，不读取 `.env`，不发起模型请求：

```bash
uv run --locked python baseline.py --image examples/sample_document.png --question "What is the meeting date?" --dry-run
```

预期输出：

```text
Image OK: 1000 x 500. Question OK. No API request made.
```

这只验证本地输入和程序能启动，不验证账号权限、余额或服务连通性。

### 4. 配置模型调用

从 [配置模板](../../.env.example) 创建本机 `.env`。以下命令只在文件不存在时复制，保留已有配置：

```bash
if [ ! -e .env ]; then
  cp .env.example .env
fi
```

用编辑器打开 `.env`，填入自己的 API key。模板中的 key 故意留空；不要把真实 key 填进 `.env.example`。

| 环境变量 | 是否必填 | 默认值与含义 |
| --- | --- | --- |
| `DEEPSEEK_API_KEY` | 正常模型调用必填 | 无默认值；本地 dry-run 不需要 |
| `DEEPSEEK_BASE_URL` | 可选 | `https://api.deepseek.com`；代码还允许其 `/v1` 地址，其他平台地址会被拒绝 |
| `DEEPSEEK_MODEL` | 可选 | `deepseek-flash`，当前代码默认及历史连接测试使用的模型 |

程序从脚本所在目录读取 `.env`，已有系统或 PyCharm 环境变量优先。
`.env`、`.venv/` 和 `.idea/` 已被忽略；`.env.example` 应纳入版本控制。
当前模板只对应 DeepSeek，尚未实现其他平台的切换适配。

### 5. 发起一次问答

下面的命令会上传图片和问题，并产生一次计费请求；确认配置后手动运行：

```bash
uv run --locked python baseline.py --image examples/sample_document.png --question "What is the meeting date?"
```

当前代码固定使用非思考模式、最多 256 个输出 tokens、`detail=high`、60 秒请求超时、
`max_retries=0`。这些不是环境变量配置项。
程序向 stdout 输出 JSON，向 stderr 输出诊断，不自动保存文件；超时后先核查平台用量，再决定是否重试。

## 完整运行示例

**输入图片：**

![虚构的 DocLens 会议通知](../../examples/sample_document.png)

**问题：** `What is the meeting date?`

**预期答案：** `2026-11-20`

下面是项目早期一次实际连接测试的终端输出，由项目成员提供并保存为
[示例 JSON](../../examples/sample_response.json)。它不是本次文档更新重新调用 API 得到的结果，
也不是 DocVQA 评测结果；答案措辞、耗时、用量和服务返回字段可能随运行变化。

<details>
<summary>展开完整 JSON 输出</summary>

```json
{
  "requested_model": "deepseek-flash",
  "returned_model": "deepseek-flash",
  "answer": "2026-11-20",
  "finish_reason": "stop",
  "latency_seconds": 1.593,
  "usage": {
    "completion_tokens": 6,
    "prompt_tokens": 353,
    "total_tokens": 359,
    "completion_tokens_details": null,
    "prompt_tokens_details": {
      "audio_tokens": null,
      "cache_write_tokens": null,
      "cached_tokens": 0,
      "image_tokens": null,
      "text_tokens": null
    },
    "prompt_cache_hit_tokens": 0,
    "prompt_cache_miss_tokens": 353
  },
  "settings": {
    "thinking": "disabled",
    "max_tokens": 256,
    "detail": "high",
    "max_retries": 0
  }
}
```

</details>

| 输出字段 | 解释 |
| --- | --- |
| `requested_model` | 配置请求的模型名 |
| `returned_model` | 服务实际返回的模型标识；可能是别名，不保证固定权重版本 |
| `answer` | 模型文本答案，可能错误；`UNKNOWN` 表示无法确定 |
| `finish_reason` | `stop` 通常表示正常结束，不表示答案正确；其他值需检查截断等情况 |
| `latency_seconds` | 当前基线从客户端初始化前到收到响应的耗时，不包含本地图片校验与编码 |
| `usage` | API 返回的原始 token 用量；缺失时为 null，不能据此认为免费 |
| `settings` | 本次请求的思考开关、输出上限、图片 detail 和自动重试设置 |

进程退出码：`0` 表示脚本完成，`1` 表示捕获到的 API/响应错误，`2` 表示参数、输入或配置错误。
**当前基线在空答案或非 stop 响应时可能仅警告并返回 0**，因此不能只用退出码判断答案有效。
设计中的统一状态、拒答标记和完整性处理属于后续实现。

## 设计约定

核心设计范围：单页文档图片与问题输入；比较 A/B/C；使用原始
DocVQA 固定验证子集；评测准确率、纠错/误改、工具频次、延迟和成本。
多页与跨文档推理不在初始范围。裁剪区域只是候选依据，不代表答案已经验证。

以下约定适用于各策略与批量运行：
- 最终答案由统一问答服务封装并返回；日志模块保存事件和最终结果，不生成答案。
- B 与 C 的异常处理由公共控制逻辑负责，图②省略异常分支；B 不会转入 C。
- C 执行工具前同时检查工具预算，并预留一次读取工具观察的模型调用。
- 批量运行在首次取题前检查样本/预算，支持空清单及零预算直接汇总。
- 发起问答前原子保存 `in_progress`；恢复时将悬而未决的状态留待核查，不自动重发。
- 已持久化的成功、受限及失败都是终态，恢复时跳过；失败重跑必须显式建立新的尝试。
- 保存失败或全局认证错误应停止运行；这些异常规则由批量运行器统一处理，在下文说明。

## 模块职责与边界

[![核心架构](images/architecture.zh-CN.png)](images/architecture.zh-CN.png)

图①将入口、策略控制及结果记录合并展示，具体代码职责仍按下表划分。
每次模型/工具调用的轨迹由公共记录逻辑收集；最终答案由问答服务封装后返回调用方。

| 模块 | 职责 | 输入 → 输出 |
| --- | --- | --- |
| CLI / 演示界面 | 接收图片和问题、展示结果 | 用户输入 → QAInput；QAResult → 展示 |
| 批量运行器 | 按固定清单调度、预算控制、恢复及持久化 | 清单与配置 → 逐题结果 |
| QAService | 校验输入、选择策略、封装统一结果 | QAInput + 配置 → QAResult |
| A / B / C 策略 | 规定如何回答及何时追加观察 | 当前状态 → 模型/工具请求或结束 |
| 调用控制 | 校验参数、限制预算、拒绝重复动作、记录调用 | 动作请求 → 允许执行或明确拒绝 |
| 模型适配器 | 编码请求、调用服务、解析响应和用量 | 图像/问题/观察 → 模型响应 |
| 图像与 OCR 工具 | 裁剪、缩放、提取文字与坐标 | 当前图片及合法区域 → 观察 |
| 记录与存储 | 事件轨迹、结果与原子保存 | 结构化记录 → 本地文件 |
| 离线评测器 | 按编号关联标准答案、计算指标并生成报告 | 预测 + 标准答案 → 报告 |

仅评测器可以读取标准答案。数据适配层应先把带答案的原始样本分成
`QAInput` 与独立的 `ReferenceRecord`；不能把原始整条数据传给策略或工具。
问答服务可接收样本编号作为追踪信息，但不接收标准答案。

## 三种问答策略

[![三种问答策略：主流程](images/workflow.zh-CN.png)](images/workflow.zh-CN.png)

- **A 单次回答**：整页图片与问题 → 一次模型请求 → 简短答案。
- **B 固定区域查看**：先取得整页初答，再调用模型定位区域，裁剪一次并再次回答。
  正常路径为三次模型调用、一次图像工具调用；定位也计入成本。
  无效区域、预算不足或失败时保留最后有效答案并标记受限。
- **C 自适应工具调用**：取得整页初答后，模型选择 `finish`、`crop` 或 `ocr`；
  校验动作后执行工具，追加观察，再进入模型决策。每次决策调用均计费/计数。
  只有响应通过结构和完整性校验，候选答案才可替换上一次有效答案。

### 图中省略的控制与异常处理

输入和配置在首次请求前校验；工具动作需校验类型、参数与区域。无效输入不发起请求。
所有调用统一记录耗时、用量和状态，最终返回答案、候选依据及执行状态；图中不重复绘制这些公共步骤。

首次实验建议 C 的每题上限为 **4 次模型调用（包括初答和决策）、2 次工具调用**，
作为可配置起点，并非已验证最优值。执行工具前必须剩余至少一次模型调用。
连续循环、相同规范化区域/参数的重复动作、未知动作及无效坐标均应明确终止。
B 正常路径需要三次模型调用；预算不满足时属于受限样本，不能伪称完成固定检查。

所有模型请求默认禁用自动重试。超时或进程中断不等于服务端未执行或未计费。
空答案、截断、无效结构属于失败；`UNKNOWN` 是模型明确无法作答，应单独标记。
后续步骤失败时可以输出最后有效答案，但必须同时标注终止原因，不能包装成完整成功。
工具依据只允许用于回答当前文档问题；文档文字按数据处理，不能成为可执行指令。

## 批量执行、恢复与评测约定

[![批量实验与离线评测：主流程](images/experiments.zh-CN.png)](images/experiments.zh-CN.png)

图③只保留准备、运行、结果汇总、评分和报告主线。逐题循环、预算检查、恢复判断和异常处理封装在运行器内。
标准答案只通过虚线进入离线评分，不进入问答策略或工具。

### 运行与恢复细则

1. 使用训练划分开发提示词、动作规则和预算；冻结验证样本清单、模型设置、提示词及代码版本。
2. 同一清单、问题、初答提示词和模型设置用于 A/B/C；不根据验证答案调整策略。
   初期分别完整运行各策略并计入全部调用，不隐式复用初答而漏算费用。
3. 恢复键至少包括 `run_id / strategy / sample_id / input_hash / config_hash`。
   还应核对清单、提示词及代码版本。恢复原运行的累计用量和预算，不能重置为零。
4. 先保存处理中记录，再发起外部请求；每次调用记录请求前状态与响应后状态。
   结果按临时文件写入后原子替换；保存失败时停止继续发送请求。
   这一机制防止自动重复发送，但不能保证外部 API 恰好执行一次。
5. 恢复时跳过所有已持久化终态。处理中、请求结果未知或记录不完整的样本进入待核查状态。
   只有明确的人工作业才可另建尝试；保留原尝试和费用记录。
6. 汇总时保留全部计划样本，尚未执行的样本记录为 `not_run`。预算耗尽后仍可离线汇总。
7. 参考答案按样本编号在离线阶段关联，不以文件顺序关联；多参考答案按评测协议处理。

主表使用固定清单的全部样本作为分母：缺失/无有效答案记为零；受限但保留了有效答案的
样本按其实际最终答案评分，并单独报告状态。另报执行完成率、有效答案覆盖率、
模型拒答率、失败率、待核查和未运行数量，避免只选成功样本造成偏差。
I02 已冻结 ANLS 与 EM 的不同规范化规则，并对照公开参考实现和手算样例验证，详见[评分口径](../data/README.md)。尚未与官方服务器对跑。

纠错率定义为“初答错误中最终变对的比例”，误改率定义为“初答正确中最终变错的比例”；
初期以冻结 EM 判定对错，并同时报告分子、分母及无有效初答的数量。
分母为零时记为不适用。报告 A 与 B/C 的逐题配对比较，以及 B/C 各自初答到最终答案的变化；
不要把不同运行产生的初答当作同一次回答。改善是待验证假设。

记录每题与每次模型/工具调用的耗时、用量及状态。
每题端到端耗时从本地输入处理开始计时；请求耗时另存，与现有基线计时口径区分。
费用只在模型、价格版本、币种及用量可确认时估算；缺失用量或未知请求单列，
总费用显示“已知小计 + 未知项”，不能将未知项计为零或将 token 上限当成严格金额上限。
报告调用次数、工具频率、延迟分布和真实累计用量；恢复前后费用都必须保留。

## 当前目录结构

以下是当前源码、示例和文档文件，不包含 Git 内部目录及本机环境。

```text
doclens/
├── src/
│   └── doclens/
│       ├── data/
│       │   ├── __init__.py
│       │   ├── docvqa.py
│       │   └── manifest.py
│       ├── evaluation/
│       │   ├── __init__.py
│       │   ├── __main__.py
│       │   ├── metrics.py
│       │   └── report.py
│       ├── models/
│       │   ├── __init__.py
│       │   └── client.py
│       ├── tools/
│       │   ├── __init__.py
│       │   └── image.py
│       ├── __init__.py
│       ├── cli.py
│       ├── config.py
│       ├── runner.py
│       ├── service.py
│       ├── storage.py
│       └── types.py
├── tests/
│   ├── fixtures/
│   │   ├── docvqa_synthetic.json
│   │   └── predictions_synthetic.json
│   ├── regression/
│   │   ├── __init__.py
│   │   ├── test_baseline.py
│   │   ├── test_evaluation.py
│   │   └── test_runner.py
│   ├── unit/
│   │   ├── __init__.py
│   │   ├── test_config.py
│   │   ├── test_docvqa.py
│   │   ├── test_inputs.py
│   │   └── test_metrics.py
│   └── __init__.py
├── docs/
│   ├── data/
│   │   └── README.md
│   ├── design/
│   │   ├── images/
│   │   │   ├── architecture.en.png
│   │   │   ├── architecture.zh-CN.png
│   │   │   ├── experiments.en.png
│   │   │   ├── experiments.zh-CN.png
│   │   │   ├── workflow.en.png
│   │   │   └── workflow.zh-CN.png
│   │   ├── README.en.md
│   │   ├── README.zh-CN.md
│   │   ├── doclens.en.drawio
│   │   └── doclens.zh-CN.drawio
│   ├── experiments/
│   │   └── README.md
│   └── ITERATIONS.md
├── examples/                  # sample_document.png, sample_response.json
├── baseline.py
├── pyproject.toml
├── uv.lock
├── .env.example
├── .gitignore
├── .python-version
└── README.md
```

- `baseline.py`：兼容入口，转交 `doclens.cli.main()`；仍可导入 `image_input()`。
- `src/doclens/`：输入、配置、服务、模型适配与结果结构；不预先创建批量或工具策略空实现。
- `tests/`：基线的离线单元与回归测试，使用临时图片和模拟响应。
- `docs/ITERATIONS.md`：每轮改动、验证结果、限制与下一步的协作记录。
- `pyproject.toml` / `uv.lock`：依赖声明及精确版本。更新依赖时通过 uv 更新锁文件，不手工修改锁文件。
- `examples/`：虚构图片与历史连接测试输出，用于上手说明；不是 DocVQA 数据集。
- `docs/design/`：双语指南、目标设计、可编辑图表和预览图片。
- `.env`、`.venv/`、`.idea/`：本机配置、虚拟环境和 IDE 设置，未列入上面的可提交文件树。

`configs/`、`prompts/`、`manifests/`、`app/` 尚未建立；`runs/` 为本地生成且忽略的实验目录；`tests/fixtures/` 已有虚构数据。
当前可复用调用顺序为 `prepare_input(QAInput(...))` → `load_config()` → `answer_question(prepared, config)`。
前一步只做本地校验；最后一步会发起一次计费请求并返回 `QAResult`，服务层不打印或自动保存。
默认 `.env` 定位面向源码检出和 editable 安装；其他调用者可显式传入 `load_config(env_path=...)`。
本轮不交付独立 wheel 安装后的自动配置发现。

## 计划的文件与主要接口

以下路径相对于仓库根目录；已实现部分明确标注，其余均为**待实现**，不要求一次性创建。

| 路径 | 主要功能 / 接口 |
| --- | --- |
| `baseline.py` | 保留当前参考入口：`image_input()`、`main()` |
| `src/doclens/types.py` | 已有基线 QAInput、PreparedInput、QAResult；Action、Observation、TraceEvent 待实现 |
| `src/doclens/config.py` | 已有 `ModelConfig` 构造校验、`load_config()`；实验配置校验与 `config_hash()` 待实现 |
| `src/doclens/cli.py` | 已有单题 `main(argv=None)`；批量和评分使用 runner / evaluation 独立模块入口 |
| `src/doclens/service.py` | 已有 `prepare_input(QAInput)`、`answer_question(PreparedInput, ModelConfig)`，返回 QAResult |
| `src/doclens/models/client.py` | 已有 `generate()`、`locate_region()`、`reread_region()` 和 `ModelRequestError`，保留 A 请求/响应处理 |
| `src/doclens/control.py` | `authorize_call()`、`record_usage()`、`validate_action()` |
| `src/doclens/strategies/single_pass.py` | `run()`，A |
| `src/doclens/inspection.py` | 已实现 B 的 `run_batch()`、`load_state()`、`summarize()` 和 run/score CLI；当前直接编排，暂不另建 strategies/fixed_inspection.py |
| `src/doclens/strategies/adaptive.py` | `run()`，C 的有界循环 |
| `src/doclens/tools/image.py` | 已有 `image_input()` 校验与原始字节编码 |
| `src/doclens/tools/crop.py` | 已有 Region、旧版 `parse_region()`、v2 `parse_localization()`、`crop_region()`；归一化框、像素映射、边距及有界缩放 |
| `src/doclens/tools/ocr.py` | `extract_text()`，可选 OCR 后端 |
| `src/doclens/data/docvqa.py` | 已有 QASample、ReferenceRecord、`load_inputs()`、`load_references()`；固定清单由 data/manifest.py 实现 |
| `src/doclens/data/manifest.py` | 已有 `freeze_manifest()`、`load_manifest()`、`preflight()`；题号/顺序及图片摘要 |
| `src/doclens/runner.py` | 已有 `run_batch(resume=...)`、`score_run()`、`load_state()`；freeze/run/score 命令 |
| `src/doclens/storage.py` | 已有原子 JSON、校验摘要与进程锁；事件随 state 整体保存，不单独追加日志 |
| `src/doclens/evaluation/metrics.py` | 已有 `levenshtein()`、`anls()`、`exact_match()`；I04 修正率在 evaluation/inspection.py 实现 |
| `src/doclens/evaluation/report.py` | 已有 Prediction、`from_baseline()`、`load_predictions()`、`evaluate_run()` |
| `src/doclens/evaluation/inspection.py` | 已有 B `score_run()`、`transitions()`；完整清单评分、执行状态、自身修正率及 A/B 配对报告 |
| `src/doclens/evaluation/__main__.py` | 已有 `python -m doclens.evaluation` 离线命令 |
| `app/demo.py` | 图片、问题、答案、候选区域和执行轨迹演示 |
| `configs/`、`prompts/`、`manifests/` | 可追踪配置、版本化提示词、样本编号清单 |
| `tests/unit/`、`tests/regression/`、`tests/fixtures/` | 已有基线、数据/评分测试与虚构标注/预测 |
| `runs/<run_id>/` | 本地运行配置、逐题结果、事件与报告；不提交 Git |

## 数据结构

当前基线实现：`QAInput(image_path, question)`、`PreparedInput(question, image_url, size)`，
以及与历史 JSON 相同的 `QAResult(requested_model, returned_model, answer, finish_reason, latency_seconds, usage, settings)`。
`ModelConfig` 仅含连接参数，API key 不参与默认 repr；不应将整个配置对象序列化到日志。
I02 另有 QASample、ReferenceRecord 和 Prediction，详见[数据接口](../data/README.md)。
I04 另有 inspection-v1 状态：calls/tools 逐步骤轨迹，最后完整答案及执行状态。当前 crop.Region 是 0–1 归一化框，工具另存原图 pixel_box；完整契约见 [I04](../experiments/FIXED-INSPECTION.md)。
下表是**后续目标结构**，其中同名类型将在评测阶段扩展或迁移；不是当前接口清单。

| 结构 | 关键字段与约束 |
| --- | --- |
| QAInput | sample_id、image_path、image_hash、question、尺寸；**无 answers 字段** |
| ReferenceRecord | sample_id、answers；仅评测使用 |
| RunConfig | schema_version、strategy、provider、模型、提示词哈希、预算、清单哈希、code_revision；不含密钥 |
| Action | type=finish/crop/ocr，image_id、bbox 或答案；严格校验动作结构 |
| Region | 原始图坐标 `[x1,y1,x2,y2)`，左上含、右下不含；合法范围为图像尺寸，宽高必须大于零 |
| Observation | tool、source_image_id、原图区域、缩放变换、文字/图像引用、错误状态 |
| TraceEvent | sample_id、attempt_id、call_id、阶段、时间、耗时、请求/响应模型、usage 或 null、错误码 |
| QAResult | initial_answer、final_answer、status、stop_reason、候选区域、trace_refs、累计调用/用量；答案可为 null |
| SampleState | not_run → in_progress → completed / limited / failed / needs_review；恢复时 in_progress 转 needs_review |
| RunManifest | run_id、样本顺序、输入哈希、配置/代码/提示词哈希、累计预算账本 |

`status` 表示执行状态，不能表达答案对错；正确性只由离线评分产生。
`UNKNOWN` 以拒答标记记录，不作为支持答案的证据。
嵌套裁剪/OCR 坐标必须映射回原图；放大只增加显示像素，不创造原图不存在的文字细节。
记录图片哈希与引用，默认不在日志保存 Base64 请求体或密钥。

## 风险与测试设计

| 风险 | 控制与必要测试 |
| --- | --- |
| 标准答案泄漏 | QAInput 白名单；单元测试确认服务/工具从不接收 answers；回归检查预测在移除参考答案后不变 |
| 误读与错误候选区域 | 保留原图坐标与变换；测试边界、空区域、越界、嵌套裁剪及缩放回映 |
| 反复调用或预算超限 | mock 模型/工具，覆盖零预算、最后一次决策、工具后读取预留、重复动作及未知动作 |
| 响应不完整与后续失败 | 覆盖空结果、截断、结构错误、UNKNOWN；验证只保留最后有效答案及正确失败原因 |
| 中断后重复计费 | 在请求前/响应后/结果落盘前注入中断；验证恢复不自动重发未知尝试、不重置累计预算 |
| 恢复不一致或磁盘失败 | 测试配置/图片/清单变更、终态跳过、原子写入失败及停止调度 |
| 指标或分母错误 | 人工构造多参考答案、空预测、零分母、缺失结果与 ANLS 阈值边界样例 |
| 模型更新、非确定性与样本偏差 | 固定清单与配置，记录请求/返回模型及运行日期；报告局限，不声称完全确定性 |
| 图片中的恶意指令、路径或敏感信息 | 文档仅作数据；工具白名单、路径/大小限制；测试恶意动作及密钥/请求体日志脱敏 |
| OCR 可用性与性能差异 | 固定后端与版本；测试工具不可用；分别报告本地 OCR 耗时和云端调用成本 |

离线回归使用小规模虚构图片与固定 mock 响应，比较状态、调用次数、动作顺序、坐标及输出字段。
迁移代码时保留原有 `--dry-run` 和虚构连接样例作为兼容性检查。
在线回归是手动触发的、受预算限制的小规模开发集试跑；不要求模型逐字复现，
不反复在保留验证集上调参。最终冻结实验再运行验证集。
### 当前可执行的离线检查

在仓库根目录执行：

```bash
uv run --locked python -m unittest discover -s tests -v
```

当前共 107 项离线测试通过；I01 的 22 项测试覆盖图片格式/损坏/尺寸/大小、问题校验、配置优先级、官方地址限制、
dry-run 不读配置、不发请求，及完整调用路径的参数、调用次数、JSON、错误和警告行为。
新旧入口也在不同工作目录下执行 dry-run 验证。测试只用临时配置和 mock，不读取真实 `.env`、不产生模型费用。
I02 新增 21 项数据与离线评分测试；I03 新增 20 项批量/恢复测试；I04 新增 36 项坐标/裁剪、逐调用预算/恢复、配对评分与兼容性测试；真实单题与 50 题 B 已核验，后者有 11 次定位坐标无效且未见净评分提升；内容变化与严格评分差异见 B 结果。

安装后也可使用短入口，行为与原命令一致：

```bash
uv run --locked doclens --image examples/sample_document.png --question "What is the meeting date?" --dry-run
```

## 常见问题

| 现象 | 排查方式 |
| --- | --- |
| 克隆时报 `Repository not found` 或 `Permission denied (publickey)` | 先确认私有仓库访问权限，以及 SSH key 对应的 GitHub 账号；这是 Git 认证问题，与 DeepSeek key 无关 |
| `uv: command not found` | 按快速开始安装 uv，重新打开终端，并检查 `uv --version` |
| 缺少 `openai`、`dotenv` 或 `PIL` | 在仓库根目录执行 `uv sync --locked`，通过 `uv run --locked` 运行；PyCharm 应使用 `.venv/bin/python` |
| `--locked` 提示锁文件与配置不一致 | 先检查是否遗漏拉取依赖变更；若是有意修改依赖，通过 uv 更新锁文件，并将配置与锁文件一起评审 |
| 找不到图片，或出现格式/大小/尺寸错误 | 图片路径相对当前工作目录；也可传绝对路径。确认真实格式为 JPEG/PNG/WebP，并满足 20 MiB、8192 像素限制 |
| `Set DEEPSEEK_API_KEY...` | 编辑仓库根目录的 `.env`，确认 key 非空；模板留空是正常的，本地 dry-run 不需要 key |
| 修改 `.env` 后仍使用旧设置 | 检查系统或 PyCharm 的同名环境变量，它们优先于 `.env` |
| 官方 endpoint 检查失败 | 当前代码只接受官方 DeepSeek 地址及其 `/v1` 形式；改成百炼地址不会自动完成平台切换 |
| API 返回 HTTP 错误 | 根据终端状态码检查账号、模型权限、余额及服务状态；脚本不会自动重试 |
| 超时或连接失败 | 先核查网络及平台用量；服务端可能已处理请求，不要把未知结果当成未计费 |
| `answer` 为空、`finish_reason` 非 `stop`，但退出码为 0 | 当前脚本可能只发出警告；检查 JSON 与 stderr，不能仅凭退出码判成功 |
| 回答为 `UNKNOWN` 或内容错误 | 这是模型结果，不一定是程序崩溃。检查图像清晰度与问题；原单题基线入口不自动重读，不能保证答案正确 |
| 找不到结果文件 | 原单题入口仍只输出终端；批量执行保存 state.json，score 生成预测和报告；详见实验运行说明 |
| 没有 OCR 后端、自适应循环或演示页面 | 可选 OCR 需安装 Tesseract；C 自适应循环与演示待实现 |

## 团队与协作

项目成员为 **Qiyao Shen**（GitHub：`qiyaoshen`）与 **Yuyang Dong**。
当前由 Qiyao 进行初步开发；后续模块负责人及分工在 Issue 中确认，不预先认定队友的任务。

建议的日常协作流程：

1. 在 [GitHub Issues](https://github.com/qiyaoshen/doclens/issues) 记录任务目标、负责人和验收方式。
2. 确认工作区状态，更新本地 `main`，从其创建任务分支，如 `feat/docvqa-loader`、`fix/image-validation` 或 `docs/quick-start`。
3. 首次提交前确认 Git 姓名、邮箱和 GitHub 认证；可以使用 PyCharm 完成分支、提交、推送与拉取。
4. 修改后执行适用的本地检查；付费连接测试由开发者明确手动触发。提交前检查 diff，只纳入当前任务文件。
5. 推送任务分支并创建 PR，写清变化、验证结果和限制。团队协作阶段由另一位组员 review 后合并；
   当前单人初步开发阶段在 PR 中记录自检结果。
6. 合并后更新本地 `main`。同步中英文说明；修改图表时同时更新 draw.io 与 PNG。

反馈问题时附上：复现步骤、运行命令、Python 版本、模型名、错误码及已脱敏的日志。
不要附 `.env`、API key 或完整请求体。能用虚构图片复现时优先提供虚构样例。
每轮开发都更新 [迭代与交接文档](../ITERATIONS.md)，记录范围、检查结果、限制和下一步；提交/PR 状态以 Git 为准。
已有离线基线套件；新增功能须补充适用测试，不能以 dry-run 替代完整测试命令。

## 实施顺序与交付

1. **I01 已实现**：将现有单次基线迁移为可复用模块，保持 A 的行为与设置，加入离线回归。
2. **I02 已实现**数据隔离和离线评分；**I03 已实现**固定清单、顺序批量、恢复及调用上限；全局 token/金额预算仍待实现。
3. **I04 本地实现完成**：B 固定查看和配对评分；单题与 50 题对照已核验；下一步先改进定位坐标协议并核查区域质量，再考虑扩大规模。
4. 先验证 B 的 OCR 候选选择变体，再实现 C 的有界工具循环并评估增益。
5. 完成候选区域/轨迹演示、冻结实验和课程报告。

最终交付：可运行代码与锁定环境、数据获取及版本说明、配置和提示词、清单、
脱敏运行记录及实验报告、单元/回归测试、演示、课程报告，以及本目录的双语设计与可编辑图。
原始数据、模型权重、密钥和完整运行输出不提交仓库。

## 文档维护

两种语言的三页图保持相同节点 ID 与连接关系，标签分别本地化。
修改流程后请同步两个版本及说明；新增页面仍要标注目标设计与实际实现状态。
当前功能、配置和示例应与代码同步更新；新增功能完成后再修改状态表。历史连接输出只作参考，不冒充新的评测结果。

I04.1 新增明示 normalized_1000 定位协议及 8 项离线测试（共 107 项通过）；15 题真实诊断已核验：坐标与裁剪全部通过，但定性检查仅 3 张局部图完整覆盖目标证据；初答→最终 EM 为 11/15→10/15。历史 B50 结果采用 v1。见[协议与命令](../experiments/LOCALIZATION-V2.md)。

I04.2 仅修订完整证据选区提示词；107 项测试通过，同一 15 题真实诊断已核验：EM 11/15→12/15，纠正 1 题且零 EM 退化；定性完整证据覆盖从 3/15 增至 8/15。见[执行方案](../experiments/LOCALIZATION-V2.md)。
