# I04.1 — 定位坐标协议 v2 / Localization protocol v2

[实验入口](README.md) · [首轮 B 结果](DEV50-5015-B-RESULTS.md) · [交接](../ITERATIONS.md)

2026-11-20：107 项离线测试通过；15 题真实诊断已完成并核验。坐标格式与裁剪执行均通过 15/15，旧 11 道坐标失败题全部恢复执行。但局部证据覆盖仍不足，初答→最终 EM 为 11/15→10/15。详见下方真实结果；不能据此宣称整体定位或准确率已改善。

> 当前源码包含后续 I04.2 的证据选区提示词修订，真实 15 题调用已完成并核验，见文末 I04.2。下方 I04.1 的 15 题结果属于修订前提示词，不代表新提示词效果。

## 问题与本轮范围

首轮 B 的 50 次定位有 11 次返回几百量级整数，违反请求约定的 0–1 小数协议。旧校验拒绝正确；旧输出未声明单位，不能直接除以 1000 作为成功记录。本轮显式切换新请求协议，验证模型是否更容易稳定返回可执行参数。没有假定旧输出一定是千分制，也没有更换模型或增加重试。

本轮仅修改定位输出协议和相应提示词/解析；初答、重答、候选区域任务描述、裁剪边距/放大、预算及评分保持原有逻辑。区域选择是否正确是另一项诊断，不声称本次协议修改解决了标题顺序或证据覆盖问题。

## 契约及代码

新版定位响应必须是严格 JSON，只有以下字段：

```json
{"coordinate_space":"normalized_1000","bbox":[250,250,750,750]}
```

- bbox 顺序为 left, top, right, bottom，必须为 0–1000 整数；原点左上，整页右下为 (1000,1000)。上例表示整页中央一半区域，非像素坐标。
- `parse_localization()` 检查声明、字段、数值类型、范围和正向非空框，然后除以 1000 转成内部 `Region` 的 0–1 坐标。千分制带来 1/1000 的坐标步长，像素映射和 2% 边距仍由原工具处理。
- 缺少单位、旧格式、浮点数、布尔值、重复键、额外字段、Markdown、越界或反向框均拒绝；不按数值猜测单位，不自动修复或重发。框在图像中是否真的对应答案，不能由类型校验判断。
- `models/client.py` 的定位提示词包含单位声明、坐标换算规则、边界与独立通用示例；不含开发集题号或答案。初答和重答提示词不变。
- `tools/crop.py` 新增 `LOCALIZATION_PROTOCOL` 和 `parse_localization()`；历史 `parse_region()` 继续严格处理旧 0–1 bbox，用于复现旧裁剪。
- `inspection.py` 保存 `localization_protocol=bbox_normalized_1000_v2` 到配置摘要；新运行只用 v2 解析。轨迹中的 bbox 仍是 0–1，原始模型文本保存于 localize 响应。
- 历史状态仍可离线评分；源码/配置不同阻止恢复旧运行。不得覆盖首轮 B 或在其中补跑 limited 样本。新协议不改变 inspection-v1 账本结构。

## 15 题诊断集与执行

诊断清单：`runs/manifests/docvqa-localization-v2-diag15.json`。当前机器已完成运行和评分，目录为 `runs/docvqa-localization-v2-diag15`；下列命令保留用于复现，不需再次执行或覆盖现有目录。冻结和预检本身不调用模型。

固定顺序：`43654,25939,9969,30041,23525,22926,18153,50914,14568,7112,2636,30614,11113,37069,52013`。

前 11 题为首轮全部坐标校验失败题；后四题分别覆盖先前成功日期定位、完整标题但答案范围变化、证据裁剪不完整、标题区域选错。样本有意按已知表现选择，**只用于诊断，不能当作独立测试集或与原 50 题均分直接比较**。诊断结果也不能视为全量失败率估计。

其他机器首次生成清单（已有文件不覆盖）：

```bash
uv run --locked python -m doclens.runner freeze \
  --annotations data/docvqa/annotations/train_v1.0_withQT.json \
  --image-root data/docvqa \
  --sample-ids 43654 25939 9969 30041 23525 22926 18153 50914 14568 7112 2636 30614 11113 37069 52013 \
  --output runs/manifests/docvqa-localization-v2-diag15.json
```

不带 `--execute` 为本地预检；加上后由开发者发起真实调用，最多 45 次（15×3），无自动重试。该上限是调用次数，不是金额上限：

```bash
uv run --locked python -m doclens.inspection run \
  --manifest runs/manifests/docvqa-localization-v2-diag15.json \
  --image-root data/docvqa \
  --run-dir runs/docvqa-localization-v2-diag15 \
  --max-calls 45 --execute
```

离线评分：

```bash
uv run --locked python -m doclens.inspection score \
  --run-dir runs/docvqa-localization-v2-diag15 \
  --annotations data/docvqa/annotations/train_v1.0_withQT.json
```

这里不传历史 50 题 `--baseline-run`，因为清单不同。分析时仅按同一题号对照旧记录，并分别报告原失败组与四题检查组。旧记录来自不同时间的独立请求，不能把所有变化归因于协议修改。

检查顺序：原始声明/坐标与拒绝原因 → 15 题执行状态和真实调用数 → 合法框对应的原图区域及证据覆盖 → 初答/重答评分变化及消耗。若格式仍不稳定，先分析原始响应，暂不扩大；若格式稳定但选区仍错误，另开定位质量改进。最终整体效果仍需相同完整清单的对照及未调参验证集。

## 验证

107 项离线测试通过；新增 8 项方法覆盖声明/整数范围/正反边界、重复键与非 JSON、历史严格解析、实际裁剪摘要、旧格式拒绝后保留初答且不重试、旧状态可评分但不可恢复。原预算、持久化、中断恢复、A 兼容及评分测试均通过。

已用当前代码在内存重新评分首轮 50 题 B，与保存 report/predictions 完全一致，原始文件摘要未变。未读取真实账号配置，未追加 API 调用。随后真实诊断结果如下；本次分析没有追加模型调用。

English summary: v2 explicitly requests integer coordinates in [0,1000] with coordinate_space=normalized_1000, validates them strictly, and converts them to the existing normalized internal Region. No heuristic repair, retries, answer-prompt or scoring changes are introduced. Legacy parsing and offline scoring remain supported; resuming an old run under new code/config is rejected. All 107 offline tests pass. The real 15-question diagnostic completed with 45 calls and 54,494 tokens: all coordinates parsed and all crops completed, including all 11 previously rejected cases. Manual review found complete target evidence in only 3 crops, partial/missing target evidence near the relevant field in 7, and incorrect rows/fields/headings in 5. This qualitative audit is not an official grounding metric. Initial-to-final EM fell from 11/15 to 10/15; no exact-match correction occurred. Protocol compliance improved on these selected cases, but evidence coverage and crop-specific answer gains remain unresolved.


## 15 题真实诊断结果（2026-11-20）

### 核验与调用

当前源码/配置/协议摘要与执行记录一致；15 张输入均与历史 B 同题输入一致。离线内存重算 predictions/report 与原文件完全相同，15 个实际裁剪的像素框、尺寸及图片摘要全部可复现。原始状态与评分文件保持不变，本次只分析记录并更新文档。

| 阶段 | 调用数 | Total tokens | 响应记录耗时合计 |
| --- | ---: | ---: | ---: |
| 初答 | 15 | 15,794 | 19.656 s |
| 定位 | 15 | 18,530 | 20.140 s |
| 重答 | 15 | 20,170 | 20.324 s |
| 合计 | 45 | 54,494 | 60.120 s |

请求/返回均为 deepseek-flash，全部 finish_reason=stop，无 API 失败、截断、未知用量或未决请求。prompt=54,015、completion=479 tokens；平均题目已观察耗时 4.059345 s，最大 4.81175 s。金额未核算。

- 同一 15 题中，旧协议 4 个框通过、11 个框被拒绝；新协议 15/15 通过，旧失败组 11/11 恢复执行。
- 15 次本地裁剪及 15 次重答均执行完成，无 invalid_region/crop_failed。
- 终态 completed=14、abstained=1：14568 的完整重答为 UNKNOWN，属于模型拒答，不是 API 失败或坐标失败。
- 这批题按旧表现选择且只有一次运行；只能说明本次协议遵循改善，不能估计未见数据上的失败率或证明模型实际坐标准确。

### 同题评分，避免与原 50 题均分混比

| 同一 15 题 | ANLS | EM |
| --- | ---: | ---: |
| 历史 B v1 最终答案（按题号取子集） | 0.747222 | 9/15 = 60.00% |
| 本次 v2 初答 | 0.777778 | 11/15 = 73.33% |
| 本次 v2 最终答案 | 0.763889 | 10/15 = 66.67% |

v2 自身重答：EM 纠正 0/4、退化 1/11（11113）；ANLS 有两题改善（7112、37069）、一题下降（11113），均值净减少 0.013889。

与旧 B 最终答案相比，多出的一题精确匹配是 23525：这次初答已补全 `$30,000 U.S.` 的末尾句点，不能归因于裁剪。11113 在本次初答重新得到参考中的完整标题，重答又缩短为公司名，与旧 B 最终相同。

旧失败 11 题子组：v1 最终 ANLS=0.871212、EM=8/11；v2 初答 ANLS=0.878788、EM=9/11，最终 ANLS=0.893939、EM=9/11。另四题检查组：v1 最终与 v2 最终均 ANLS=0.40625、EM=1/4。本表为诊断，不作独立泛化效果结论。

### 全部 15 张实际裁剪的目视检查

按“目标文字是否完整可见，且能关联到所问字段”进行定性检查，类别互斥：完整 3 题；接近相关字段但目标文字被截断/遗漏 7 题；错误字段、行或标题 5 题。不是官方框标注或 IoU 评测，也未用该分类替换 ANLS/EM。原图补查了 A.Singh 表格、家庭地址邮编、邮箱段落及碳酸钙表格。

| 题号 | 裁剪中实际可见的证据 | 判断 |
| --- | --- | --- |
| 43654 | Initiation Date 行，但年份右端被截断 | 不完整 |
| 25939 | Income and Expense Statement 行，右侧姓名只剩部分 | 不完整 |
| 9969 | RJR Representative's Name 与完整 J. L. BRYANT | 完整 |
| 30041 | DATE EFFECTIVE 标签，但右侧日期不在框内 | 不完整 |
| 23525 | 金额行左侧被截断，并包含下方 Approved 手写金额 | 不完整 |
| 22926 | 出生日期下部及 Hours Per Year，未含家庭地址邮编 | 错字段 |
| 18153 | ISSUE DATE 与完整 09/28/93 | 完整 |
| 50914 | 页尾转发说明正文，邮箱段落在上方 | 错段落 |
| 14568 | R.G.Jacob、A.Nayak、R.Srinivasan 等行，不含 A.Singh | 错行 |
| 7112 | RJR Program 标签及编号前几位，编号后部被右边界截断 | 不完整 |
| 2636 | 镁盐及硫酸钙等行，未包含下方碳酸钙及其数值 | 错行 |
| 30614 | 完整 Submitted March 16, 1953 | 完整 |
| 11113 | 标题中后段，左边公司名开头被截断；区别于 v1 的完整标题框 | 不完整 |
| 37069 | INVESTMENTS 段落左侧，右端含 short- 的文字被截断 | 不完整 |
| 52013 | 仍为第一个标题且右端被截断；第二个标题在页面更下方 | 错标题 |

多个缺失目标证据的框仍对应正确最终答案，例如邮编 22926、邮箱 50914、日期 30041。重答同时接收整页与局部图，因此正确答案不能作为选区正确的证据，也不能由此确定模型内部依赖哪张图。

重点变化：14568 从错误的 35 变为 UNKNOWN，参考为 34，评分均为 0；不能称为纠错成功。7112 从 600038 改为 600838，参考为 600898，ANLS 2/3→5/6，但局部图缺少完整编号，不能证明局部图提供了完整纠错证据。37069 再次得到 short-term basis（参考 short-term），ANLS 0→0.625。11113 仍表现为完整标题→公司名的答案范围变化，ANLS/EM 1→0，且本次框比旧框更不完整。

### 后续方向

当前优先级由坐标格式转向证据覆盖，不立即扩大实验或进入自适应循环。下一版应先在不增加请求阶段的条件下，尝试要求模型选取完整字段行、表格上下文或段落，显式保留完整值与标题顺序；检查工具结果的实际覆盖，而非只统计框格式通过率。更宽的框可能缓解截断，但不能自动解决错行或错标题，仍须逐题核验。此方向尚未实现或调用；若引入 OCR/候选区域选择或额外验证请求，应另行记录策略版本、消耗和对照。

### 本次产物摘要

- manifest content hash：`5a53337e8944c7731e2bc008b650a9fbba418ef70577f3002cbd581747b50d4d`
- code hash：`65e9316a8bb065fcbe2e21fdfc8976f4dee568807b688922b2f1131a64f252fd`
- state.json：`2d2dec91aba1de2af8f8ed3ce0f099253a3dafbe5286f999bf485a5bc42c0ffd`
- predictions.json：`c85f5d88a92dee9252ef23ad914089756aeb9e0ea3370dbee2e8c45e84bc9b9d`
- report.json：`215dc34e8dd4dd8a89df2249fc74f49d2904447cbfa9f663e10233d2aa731fab`


## I04.2 — 完整证据选区提示词（2026-11-20，真实诊断已核验）

本轮只修改 `src/doclens/models/client.py` 的 LOCALIZE_PROMPT 及解释性注释：按问题要求匹配目标实体/字段/关系；表格保留目标行标签、值与列标题；表单保留标签和完整值；按阅读顺序选择指定标题；正文保留完整句段及换行；框住完整证据块，避免截断数值或文字。提示词没有题号、参考答案或人为指定的坐标。

坐标协议仍为 `bbox_normalized_1000_v2`；初答、重答、裁剪参数、次数上限和评分不变。用提示词摘要标识实验变体，而非把语义提示词变更误称为新坐标协议。没有新增 OCR、验证请求或自适应重定位。

### 离线验证与版本

- 107 项离线测试通过。本轮未增加只检查提示词措辞的测试，测试结果不代表模型选区质量改善。
- 修改前后逐项比较运行配置，仅 localization_prompt_hash 改变；初答/重答提示词和裁剪参数相同。
- 上版定位提示词摘要：`ec6296d9044ea9d574f25d57c6d08c815d32bfc66cc0d5388a3424cfb51ed91a`。
- 本版定位提示词摘要：`1ad66ede962e5c94dfce0b86685a0f3837023fb69d14c7db90c7e148787c0c33`。
- 本版源码摘要：`c6ad53e0c352542488af468ac39a9b5daa396a0f076671515a873eda19ee9a4c`。
- 复用同一 15 题清单与顺序；本地预检完成，api_calls=0。旧实验产物不改写；新配置/源码不能恢复旧运行。

### 执行与评测

当前机器已完成以下执行与评分，无需重跑。以下命令保留作复现说明，正常路径 15×3=45 次真实模型请求；不带 --execute 为纯本地预检。使用独立目录，不删除或覆盖历史运行：

```bash
uv run --locked python -m doclens.inspection run \
  --manifest runs/manifests/docvqa-localization-v2-diag15.json \
  --image-root data/docvqa \
  --run-dir runs/docvqa-evidence-prompt-diag15 \
  --max-calls 45 --execute
```

完成后离线评分：

```bash
uv run --locked python -m doclens.inspection score \
  --run-dir runs/docvqa-evidence-prompt-diag15 \
  --annotations data/docvqa/annotations/train_v1.0_withQT.json
```

不向 --baseline-run 传入旧 B 目录：该参数只支持 A 运行。后续按 sample_id 对照新旧两次 B 的记录，分别比较初答→重答及最终答案；不得把初答随机变化归为工具收益。

先检查协议/裁剪通过率，再逐一审阅全部 15 个区域，沿用完整证据、不完整证据、错区域的定性标准，并记录框面积变化（防止仅靠接近整页的框获得覆盖）。重点看先前完整的 3 题是否退化，以及先前不完整 7 题、错区 5 题是否改善。最后比较 ANLS/EM、纠正/退化、tokens 和耗时。完整证据覆盖提高也不等于证明最终答案依赖局部图。

诊断集用于开发且已见过错误，不能作独立测试结论。一次观测也无法排除模型输出波动；若改善有限，优先讨论 OCR/版面候选区域，避免无止境修改提示词。该备选方向尚未实现。真实诊断结果见下方记录。

English handoff: I04.2 changes only the localization prompt to request the correct entity/row/ordinal heading and complete contextual evidence. The v2 coordinate protocol, initial/reread prompts, crop settings and scoring remain unchanged. All 107 offline tests pass; only the localization prompt hash changed in configuration. The real same-manifest diagnostic completed with 45 requests, 59,265 tokens, all crops successful and no abstentions. Initial→final ANLS improved 0.777778→0.886111 and EM 11/15→12/15: one correction (14568), no exact-match regressions. Qualitative complete evidence coverage increased from 3 to 8 crops, with 4 partial and 3 wrong regions remaining. Mean padded crop area rose from 2.23% to 3.78% of the page, maximum 10.98%; this is not full-page cropping. Review coverage and region size before interpreting answer scores. This is a development diagnostic, not held-out evidence of improvement.


### I04.2 真实结果与审阅（2026-11-20）

运行：`runs/docvqa-evidence-prompt-diag15`；对照：`runs/docvqa-localization-v2-diag15`。同一 15 题清单、顺序及输入图完全一致；配置对比只有定位提示词摘要改变。当前源码与执行摘要一致，内存重新评分等于原 report/predictions；15 个实际裁剪的 bbox、像素框、尺寸和 PNG 摘要全部复现一致。分析未追加模型调用、修改代码或改写原始结果。

| 指标 | 上一轮 I04.1 | 本轮 I04.2 |
| --- | ---: | ---: |
| 定位协议/裁剪通过 | 15/15 | 15/15 |
| 调用数 | 45 | 45 |
| 终态 | 14 completed、1 abstained | 15 completed |
| 总 tokens | 54,494 | 59,265 |
| 平均题目已观察耗时 | 4.059345 s | 5.391353 s |
| 最终 ANLS | 0.763889 | 0.886111 |
| 最终 EM | 10/15 | 12/15 |

本轮初答 ANLS=0.777778、EM=11/15；重答后 ANLS=0.886111、EM=12/15。自身 EM 纠正 1/4（14568）、退化 0/11；ANLS 改善两题（14568：0→1、37069：0→0.625），其他分数不变。与上一轮最终相比，14568 和 11113 变成精确匹配；前者是本次真实初答→重答纠正，后者是本次保持初答而未再次缩短标题，并非从错误初答纠正。

两次初答汇总相同不等于文本相同：7112 本次初答为 600938，上次为 600038，ANLS 恰巧均为 2/3。本次重答 600088，参考 600898，ANLS 仍为 2/3；相较上次重答 600838 的 5/6 反而下降。全部最终非精确匹配题为 7112、37069、52013。

| 阶段 | 调用 | Tokens | 响应记录耗时合计 |
| --- | ---: | ---: | ---: |
| 初答 | 15 | 15,794 | 26.077 s |
| 定位 | 15 | 21,275 | 27.657 s |
| 重答 | 15 | 22,196 | 26.122 s |

45 次请求/返回模型均为 deepseek-flash，finish_reason=stop。无 API 失败、未知用量、未决请求或拒答。prompt=58,780、completion=485 tokens；最大题目已观察耗时 7.911484 s。Tokens 比上一轮多 4,771（约 8.76%）；平均题目耗时高约 32.81%。连未改变提示词的初答阶段也变慢，因此不能将全部耗时增长归因于提示词长度。人民币费用未核算。

### I04.2 全部裁剪的定性审阅与面积

沿用前轮目标证据完整性标准：完整 8 张、不完整 4 张、错区域 3 张。严格记录字符边缘的截断，即使仍能猜出文字也不算完整；这是人工定性审阅，存在边界判断，不是官方框标注或自动定位精度。无人工框/参考答案送入推理。

| 题号 | 上轮→本轮分类 | 本轮观察 |
| --- | --- | --- |
| 43654 | 不完整→完整 | Initiation Date 与完整日期均可见 |
| 25939 | 不完整→不完整 | 已包含更多姓名，但最右侧 Jones 仍被截断 |
| 9969 | 完整→不完整 | 姓名仍可辨认，但顶部贴边且文字上沿被截断，按严格标准记退化 |
| 30041 | 不完整→完整 | DATE EFFECTIVE 标签和完整 8/82 均可见 |
| 23525 | 不完整→不完整 | 完整金额已出现，但实体名左缘及 Current grant 标签右端仍有截断 |
| 22926 | 错区域→错区域 | 仍为出生日期/Hours Per Year，没有家庭地址邮编 |
| 18153 | 完整→完整 | ISSUE DATE 和完整日期 |
| 50914 | 错区域→完整 | 目标人名及完整邮箱均可见；无关段落边缘有截断不影响所问证据 |
| 14568 | 错区域→完整 | 完整表格包含列标题、A.Singh 和对应 34 |
| 7112 | 不完整→不完整 | RJR Program 标签可见，编号大部分仍在框外 |
| 2636 | 错区域→错区域 | 镁盐及硫酸钙附近，仍未到下方碳酸钙目标行 |
| 30614 | 完整→完整 | 底部完整 Submitted 日期 |
| 11113 | 不完整→完整 | 公司名和完整协议标题均保留 |
| 37069 | 不完整→完整 | INVESTMENTS 相关段落和跨行 short-term basis 均保留 |
| 52013 | 错区域→错区域 | 仍为第一个标题，且左端被截断 |

上轮完整 3 题中 2 题保持、1 题退化；不完整 7 题中 4 题转完整；错区 5 题中 2 题转完整。不能用最终答对与否替代证据审阅，例如 22926/2636 仍然答对但框中无目标证据。

面积按实际加边距后的 pixel_box 面积除以原图面积计算，缩放不计入占比。均值 2.2327%→3.7789%，中位数 1.8866%→2.6280%，最大值 5.0579%→10.9814%。本轮最大框为 14568 的完整表格，没有通过裁剪接近整页来获得覆盖；但更大局部图可能增加图像 token 消耗。

### 解释与下一步

本轮出现一个有明确图像证据支持的纠错案例：14568 初答 35，裁剪包含正确表格行，重答为 34。它支持继续研究局部查看，但重答同时收到整页，尚不能单独证明裁剪相对于额外整页重答的因果收益。15 题是已用于诊断和提示词改进的开发样本，不能用 80% 宣称整体 DocVQA 准确率。

保留本版为后续固定查看 B 的候选基线；不继续无边界增加提示词。剩余错行/标题和截断说明应评估 OCR/版面候选区域选择，由模型选候选块、程序组合坐标，作为独立变体而非覆盖本轮。验证泛化前仍需相同完整清单及未用于调参的数据；自动自适应重定位暂未实现。本轮仅分析、记录，未开发或运行这些后续方案。

产物 SHA256：

- state.json：`bb3b26f26fad7f902a5b5b37cfdd4cf718ac14fd4d8c913a29b19782255c4cdb`
- predictions.json：`06bcd6e7548fd04df7cb4a9a0c4c6150a03b2f5fe64e8261b8488fac96ac54d1`
- report.json：`02bded17f72bf5b695e97a3fcf33473d79d3d44679fbe8b1aa918975579fc8c2`
