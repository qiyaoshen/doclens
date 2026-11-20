# DEV50-5015 — B 固定区域查看结果 / Fixed inspection results

[实验入口](README.md) · [B 实现与命令](FIXED-INSPECTION.md) · [历史 A 结果](DEV50-5015-RESULTS.md) · [交接](../ITERATIONS.md)

2026-11-20 核验。开发者已完成真实调用和离线评分；本轮分析没有追加模型请求。固定 50 题训练开发集上的 B 未获得净评分提升，不据此推断全部 DocVQA 或裁剪方法的一般效果。

## 运行与核验

- B：`runs/docvqa-train-dev50-5015-b`；历史 A：`runs/docvqa-train-dev50-5015`。
- 清单：`runs/manifests/docvqa-train-dev50-5015.json`，50 张不同页面，每页一题；抽样与排除规则见 [DEV50](DEV50-5015.md)。
- 清单内容摘要：`6bd1a062b7d45cd8d9c93d3099426f987df964d36df6355fa0daecee751e3b04`。
- A 源码摘要：`16093b5e72e4e68ff1cd8d667461a5f5fd8b0295a278c43ab3e8a0b43f5523cb`；B：`0c8edc673ccce7da5f963a00f84573cd2c7e7bb915f3bd2a01d703b090789e53`。
- 核验状态完整性、相同清单/顺序、标注与 50 张输入图摘要、B 当前源码及配置一致；内存重新评分与保存的 predictions/report 完全一致。39 次裁剪按原坐标重建，像素框、尺寸及 PNG 摘要全部一致。
- 原始 state/predictions/report 保持不变；无提示词、评分规则、参考答案或推理代码修改。原始数据与运行文件继续保持 Git 忽略。

## 调用和执行状态

| 阶段 | 调用数 | Prompt tokens | Completion tokens | Total tokens | 响应记录耗时合计 |
| --- | ---: | ---: | ---: | ---: | ---: |
| initial 整页初答 | 50 | 50,519 | 266 | 50,785 | 62.352 s |
| localize 区域定位 | 50 | 53,019 | 1,062 | 54,081 | 66.103 s |
| reread 整页与局部重答 | 39 | 52,813 | 195 | 53,008 | 53.423 s |
| 合计 | 139 | 156,351 | 1,523 | 157,874 | 181.878 s |

139 次请求/返回模型均为 `deepseek-flash`，finish_reason 均为 stop。无 API 失败、截断、未决请求或未知 usage。预算为 150 次，未耗尽；39 题完整执行三次调用和一次裁剪，11 题在定位校验后结束，保留初答，因此 `39×3 + 11×2 = 139`。工具尝试和完成均为 39。

执行状态为 **completed=39、limited=11**。评分顶层 completed=50 仅表示 50 题均有可评分的完整答案，不表示全部完成三阶段查看。主指标始终以全部 50 题为分母。

平均题目已观察耗时 3.707447 s，最大 5.010116 s，合计 185.372359 s；含本地处理，区别于模型响应耗时和整条命令的墙钟时间。历史 A 为 50 次调用、50,788 tokens、平均 1.65682 s。B 调用数为 A 的 2.78 倍、total tokens 为 3.1085 倍、平均题目耗时为 2.2377 倍。运行时间和缓存情况不同，不能把 token 比直接当人民币费用比；金额仍未核算。

## 主指标及答案变化

| 结果 | ANLS | EM | 精确匹配题数 |
| --- | ---: | ---: | ---: |
| 历史 A | 0.868000 | 0.82 | 41/50 |
| B 本次初答 | 0.869667 | 0.82 | 41/50 |
| B 本次最终答案 | 0.862167 | 0.80 | 40/50 |

- B 初答→最终：ANLS 减少 0.0075；EM 减少 2 个百分点。按 EM，纠正 **0/9**，退化 **1/41**（2.439%，11113）。按逐题 ANLS，1 题改善（37069：0→0.625）、1 题退化（11113：1→0），其余不变。不能将“0 次 EM 纠正”理解为完全没有局部改善。
- 历史 A→B 最终：ANLS 减少 0.005833；EM 减少 2 个百分点。EM 纠正 **1/9**（9980），退化 **2/41**（23525、11113）。9980 和 23525 的变化已经发生在 B 初答，不能归因于裁剪。
- B 重新发送初答请求，没有复用历史 A 输出。同一模型别名和请求配置不保证不同时刻输出相同；本次观察不能确定变化源于采样还是服务端其他因素。

## 11 次定位校验失败

全部是合法 JSON 中的坐标数值超出约定范围，并非 JSON 围栏、缺字段或 API 错误。接口要求 0–1 小数，但模型返回了几百量级的整数。例：43654 返回 `{"bbox":[233,345,480,369]}`。

| 题号 | 返回 bbox |
| --- | --- |
| 43654 | [233,345,480,369] |
| 25939 | [169,681,755,718] |
| 9969 | [73,240,579,273] |
| 30041 | [618,192,930,219] |
| 23525 | [708,292,908,314] |
| 22926 | [779,449,946,487] |
| 18153 | [4,95,725,142] |
| 50914 | [601,843,871,862] |
| 14568 | [95,323,463,352] |
| 7112 | [479,190,608,214] |
| 2636 | [629,576,784,601] |

这 11 题占全部样本 22%；其中 8 题初答精确匹配，3 题未匹配（23525、14568、7112）。程序严格拒绝，未执行裁剪和重答。仅凭数值范围不能确定模型意指像素坐标还是 0–1000 归一化坐标；本次没有自动除以 1000 或按原图尺寸猜测换算。此结果说明当前定位提示词的协议遵循不稳定，不意味着 11 题全都没有找到相关文字。

## 关键案例与目视核验

| 题号 | 历史 A → B 初答 → B 最终 | 解释 |
| --- | --- | --- |
| 9980 | `7/1/99` → `7/1/98` → `7/1/98` | 参考为 `7/1/98`。最终裁剪包含手写生效日期，但正确答案在初答已出现；不计作 B 自身纠正。 |
| 23525 | `$30,000 U.S.` → `$30,000 U.S` → 不变 | 少最后一个句点，金额没有改变；ANLS 1→0.916667，EM 1→0。原图可见该金额；定位被拒绝，变化发生在初答。 |
| 11113 | `R. J. REYNOLDS BRAND DISTRIBUTION AGREEMENT` → 相同 → `R. J. REYNOLDS` | 参考采用整行标题，问题询问公司名。重答缩短为公司名，EM/ANLS 由 1→0；属于严格评分退化及答案范围差异，不能称为把公司认错。裁剪完整保留整行标题，并非截掉后半行。 |
| 37069 | `cost` → `cost` → `short-term basis` | 参考 `short-term`，ANLS 0→0.625、EM 仍为 0。原页既有成本计价，又有短期投资描述。裁剪仅保留相关段落右侧及部分文字，缺失左侧和换行的完整短语；重答还收到整页，不能证明改善由完整局部证据带来。 |
| 52013 | `THE MARKETING TOXIC WORKING GROUP` → 相同 → 相同 | 问第二个标题，参考为页面下方 `DISSEMINATION OF DATA`；实际裁剪了第一个标题。坐标合法且裁剪执行成功，不代表区域选择正确。 |

上述四张实际裁剪（9980、11113、37069、52013）已离线重建并目视查看，23525、37069、52013 原页亦已查看。没有逐一人工标注全部 39 个框，因此不报告总体定位准确率。

最终 10 道非精确匹配题：28922、52013、37069、23525、33566、47746、14568、11113、39419、7112。除表中案例外，28922/33566 仍回答过长，47746 仍包含两个日期，39419 仍多美元符号；14568 的 35 对参考 34、7112 的 600038 对参考 600898 均因定位失败而未重读。参考与评分口径不因人工解释而更改；历史案例详情见 [A 结果](DEV50-5015-RESULTS.md)。

## 下一步及限制

1. 优先单独验证并改进定位坐标协议，记录显式坐标空间和边界；不得用猜测转换覆盖本次原始结果。若加入错误反馈/修复请求，必须单独计费、限次、保存轨迹，并作为新策略版本比较。
2. 在开发样本上核查区域是否覆盖题目所需证据，尤其标题顺序、表格行与跨行文字。格式合法率和区域质量分开记录；这些诊断题不能充当新的独立测试集。
3. 后续比较增加“只对整页再答一次”的对照，以区分额外推理与裁剪信息贡献；统一初答/重答的答案格式要求时应版本化，并重新建立公平对照。当前尚未实现或执行这些变更。
4. 暂不直接扩大规模或宣称自适应策略能提高准确率。先提高工具协议可靠性，再评估是否需要查看、何时停止；策略稳定后使用未用于调参的验证集。

这是训练开发集的一次配对观测，仅 50 题。未检验统计显著性，没有证据断言 B 普遍更差或工具无效；当前明确结果是额外消耗较大、未观察到净评分收益，且存在定位协议与证据质量问题。

## 原始文件快照

| B 文件 | SHA256 |
| --- | --- |
| state.json | `dac1b291bac4deb64d91f868fbd8911b41b568ff4c8f73c124dafe8cfc7bc324` |
| predictions.json | `d3459c4628e23683b2e3fe811c446825f186b3079acf26bc90423809ade838aa` |
| report.json | `5f8fc88ab8862e4f1a264dc352011196f45a11b8db346c558c602a35cbe78b1d` |

English summary: On the frozen 50-question training development set, B used 139 calls and 157,874 tokens. All API responses ended normally; 39 inspections completed and 11 retained their initial answers after out-of-range localization coordinates. B initial→final ANLS was 0.869667→0.862167 and EM 0.82→0.80: no exact-match corrections, one exact-match regression, and one partial ANLS improvement. Historical A→B shows one correction and two regressions, but the date correction and punctuation regression already occurred in B's independent initial pass. The remaining regression shortens a title to the company name; it is a strict-score/answer-scope mismatch, not evidence of misrecognizing the company. Inputs, configuration, source, scores and all 39 crop hashes were verified offline without additional API calls. Fix localization protocol reliability and assess evidence coverage before scaling; crop-specific benefit and held-out performance remain unproven.
