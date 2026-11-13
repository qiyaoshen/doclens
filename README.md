# DocLens

Document question answering with visual understanding and adaptive tool use.

Course project for MSBD 5015 — Artificial Intelligence, HKUST.

## Overview

DocLens aims to answer natural-language questions about document images.
It combines a vision-language model with tools for inspecting relevant
regions, including cropping, zooming, and OCR.

We investigate whether targeted inspection and adaptive re-reading can
improve answer accuracy while controlling inference time and cost.

## Project Status

A single-image, single-request baseline is implemented and has passed a
synthetic connection test. DocVQA evaluation and adaptive tool use are not
implemented yet; no benchmark results are available.

## Planned Scope

- Single-page document-image question answering.
- A pretrained vision-language model with cropping, zooming, and OCR tools.
- Adaptive tool use within a fixed tool-call budget.
- A demo showing answers and proposed supporting regions.

Multi-page and cross-document reasoning are outside the initial scope.

## Evaluation Plan

We will use the original DocVQA dataset and compare:

1. Single-pass answering.
2. One additional region-inspection step for every question.
3. Adaptive inspection based on the available evidence.

Evaluation will include ANLS, exact-match accuracy, correction and
regression rates, tool-call frequency, latency, and inference cost.

A fixed subset of the official validation split will be reserved for
evaluation. Reference answers will not be available to the agent.
Benefits of adaptive re-reading will be tested rather than assumed.

## Development

The baseline uses Python 3.12 with dependencies managed by uv.
See the single-pass baseline instructions below for setup and execution.

Keep datasets, model weights, local credentials, and generated outputs
outside version control. Document how to obtain required resources.

## Collaboration

- Use Issues to describe tasks and bugs.
- Develop each change on a separate branch.
- Open a pull request describing the change and how it was checked.
- Ask a teammate to review before merging into `main`.

## Team

- Qiyao Shen
- Yuyang Dong

## References

- DocVQA: https://www.docvqa.org/
- PaddleOCR: https://github.com/PaddlePaddle/PaddleOCR

## Single-pass baseline

Use Python 3.12 and run `uv sync` to install locked dependencies.
Set PyCharm to use `.venv/bin/python`.
Create a local `.env` with `DEEPSEEK_API_KEY`,
`DEEPSEEK_BASE_URL=https://api.deepseek.com`, and
`DEEPSEEK_MODEL=deepseek-flash`. Never commit the key.

Local validation (no API call):

```bash
uv run python baseline.py --image examples/sample_document.png --question "What is the meeting date?" --dry-run
```

Remove `--dry-run` to send the image and question to DeepSeek (billable).
The synthetic connection-test answer is `2026-11-20`; this is not a DocVQA evaluation.
The script makes one request, disables thinking and automatic retries,
and limits output to 256 tokens. It prints the answer, model, finish reason,
latency, settings and raw token usage. Costs are not inferred from hardcoded prices.
A timeout does not guarantee that the provider did not process or bill the request.

API format references: https://api-docs.deepseek.com/guides/vision/
and https://api-docs.deepseek.com/guides/thinking_mode/

## 基线代码阅读指南

### 当前文件职责

| 文件 | 用途 |
| --- | --- |
| `baseline.py` | 命令行入口、图片校验、单次模型调用及结果输出 |
| `examples/sample_document.png` | 虚构连接测试图片，非 DocVQA 样本 |
| `pyproject.toml` | Python 最低版本要求及直接依赖声明 |
| `.python-version` | uv 默认采用的 Python 版本 |
| `uv.lock` | 依赖精确版本，供队友复现；通过 uv 更新，不手工编辑 |
| `.env` | 本机密钥与服务配置，不提交 Git |
| `.venv/` | 本机虚拟环境，不提交 Git |

### 程序流程

1. `image_input()` 校验文件格式、大小和尺寸，将原始图片编码成 data URL。
2. `main()` 解析图片路径和问题；`--dry-run` 在本地校验后直接结束。
3. 正常运行时读取脚本旁的 `.env`，已有环境变量优先。客户端向 DeepSeek
   发送问题和图片，采用非思考模式、最多 256 个输出 tokens、无自动重试。
4. stdout 输出 JSON；错误和警告写入 stderr。程序不自动保存结果文件。

`detail=high` 是发送给服务的图片处理参数，不保证服务端不缩放原图。
此版本不执行本地 OCR、裁剪、Agent 工具调用或自适应重读。

### 输出字段与判断方式

| 字段 | 含义 |
| --- | --- |
| `requested_model` | 配置中请求的模型名 |
| `returned_model` | API 返回的模型名，可能仍是别名，不保证固定权重版本 |
| `answer` | 模型文本答案，可能错误；`UNKNOWN` 表示模型无法确定 |
| `finish_reason` | `stop` 通常表示正常结束，但不代表答案正确 |
| `latency_seconds` | 客户端初始化至请求完成的耗时，不含图片编码 |
| `usage` | API 原始 token 用量；未返回时为 null，不能据此假定免费 |
| `settings` | 此次运行使用的思考开关、输出限制、图片 detail 和重试设置 |

进程退出码：`0` 表示流程完成，`1` 表示 API 或响应错误，`2` 表示参数、
本地输入或配置错误。答案为空或被截断时会显示警告，仍可能返回 `0`，
因此批量评测不能只依赖退出码判断结果是否有效。

认证或权限错误时检查本地密钥、模型权限和账号状态；超时或连接错误时，
先查看平台用量，再决定是否重试。不要将 `.env`、完整密钥或调试请求体粘贴到 Issue。
