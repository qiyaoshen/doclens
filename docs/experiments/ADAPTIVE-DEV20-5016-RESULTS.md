# I06.2 — C1 新 20 题开发实验结果

2026-11-21 香港时间 19:37 开始运行；20 题完整执行并核验。当前源码、提示词、输入与冻结清单匹配；本次分析未追加 API 调用，未改源码、预测、参考答案或评分规则。

## 核心结果

| 指标 | 结果 |
| --- | ---: |
| 完成样本 | 20/20 |
| 初答 / 最终 EM | 18/20 = 0.90 / 18/20 = 0.90 |
| 初答 / 最终 ANLS | 0.993889 / 0.993889 |
| finish / crop | 17 / 3 |
| 请求：initial / decide / reread | 20 / 20 / 3 |
| 总请求 / 上限 | 43 / 60 |
| 纠正 / 退化 | 0/2 初答非精确匹配 / 0/18 初答精确匹配 |
| 成功裁剪 | 3/3 |
| 无效动作、失败、拒答、未知请求 | 均为 0 |

所有 20 个最终答案字符串都与初答完全相同。C 的两条分支均已真实执行且记录正常；本批没有观察到回答质量提升或退化。3 道 crop 题初答本来都正确，不能把 crop 组的满分当作纠错成功。

finish 组 15/17 精确匹配，ANLS=0.992810；crop 组 3/3 精确匹配，ANLS=1。模型自行选择动作，两组难度与内容不同，组间分数不能用作工具的因果效果比较。

## 两道非精确匹配题

| 题号 | 初答与最终答案 | 参考答案 / 分数 | 原图核查 |
| --- | --- | --- | --- |
| 26822 | Robert Shank, M.D | 最近参考为 Robert Shank, M.D.；ANLS=17/18，EM=0 | 收件人正确，缺少最后一个句点。其他参考为 Doctor Shank、Robert Shank，均不与当前字符串精确相同。这是标点差异，不应笼统描述为认错收件人 |
| 54796 | WILLIAM J DARRY | William J Darby；ANLS=14/15，EM=0 | 姓名在页面上下各出现一次，扫描字形断裂，B/R 容易混淆。输出与参考相差一个字母；模型选择 finish，未追加查看。保留原标注评分，不仅凭这次人眼检查宣布参考错误，也不能证明裁剪一定能修正 |

两题都选择 finish，因而没有发生纠错；但这 20 题初答总体已接近满分，没有 ANLS=0 的题，不能据两个细微差异认定 C 完全不具备发现复杂错误的能力。

## 三次真实裁剪

| 题号 | 结果 | 区域核查 |
| --- | --- | --- |
| 2119：Colorado 邮编 | 80217 → 80217 | 选中邮寄地址附近，但局部图下沿截断了 Denver, Colorado, 80217 这一行的部分字符，左侧文字也被截断；正确回答不证明裁剪完整，重答仍可读取整页 |
| 44653：Y 轴单位 | % → % | 局部覆盖纵轴刻度的百分号，提供了足够的单位证据，但初答已正确 |
| 58194：发票号下方日期 | Nov. 9, 1981 → Nov. 9, 1981 | 日期完整可见，但发票号未包含在局部图中；“位于发票号下方”的关系依赖原图上下文 |

全部局部图从原始输入离线重建，像素框和图像摘要与工具记录一致。没有给模型补发这些审阅图，也没有调整框后重跑。本次裁剪成功指工具执行有效，不代表几何选区和上下文已经完美。

## 用量与耗时

| 阶段 | 请求数 | total tokens | 已记录请求耗时合计（秒） |
| --- | ---: | ---: | ---: |
| initial | 20 | 19,116 | 29.950623 |
| decide | 20 | 24,481 | 27.509705 |
| reread | 3 | 4,030 | 4.239549 |
| 合计 | 43 | 47,627 | 61.699877 |

总 prompt=47,333、completion=294，无未知用量；输入缓存命中/未命中为 2,560/44,773。题目已记录总耗时 62.171176 秒，平均 3.108559 秒，最大 5.168072 秒；包含本地处理和保存，比模型请求耗时略大，不等于完整命令墙钟时间。金额未估算。

相对于同次运行的 initial 阶段，C 增加 23 次请求和 28,511 tokens，总 token 为初答阶段的约 2.49 倍（增加 149.15%）。决策阶段约占总 tokens 的 51.4%，额外代价主要不在三次裁剪本身。

相对于“20 题全部成功走三次请求”的理论固定查看路径，43 次少于 60 次，少 17 次（28.3%）。本批未实际运行 B，也未运行独立 A；不能声称相对 B 实测节省相同比例的 token、金额或耗时。initial 是本次 C 内部的基线参照，不是独立 A 实验。

## 核验记录

- 状态结构、每阶段账本、动作与工具关联、源码及输入摘要均通过校验。
- 在临时目录复制 state 后重新离线评分，predictions/report 与原文件一致；原始产物未改写。
- 全部三次裁剪的像素框和 SHA256 复现一致，已目视查看；两道非精确匹配题查看原图。
- 实现验证仍为 I06.1 的 157 项离线测试。本次只分析结果并更新文档，不改实现、不重复测试或请求模型。

| 对象 | SHA256 |
| --- | --- |
| manifest payload | 8a5825a44afdd4acb03d7a1a520796bae4d7d26d89bffcad4e732c33ecb3825d |
| code | 583cb85c3717d3100da966cd03dcbd30d48c589ab083d1a7f78c236ced182d13 |
| state.json | 8f2cab3086343a38404817df68c443b92ffd791d62c157f9cf136b0654433c21 |
| predictions.json | 8c45d7301d3ff045d9183071b2cc236c4c97be007c4e102f1118bdbaa4be9853 |
| report.json | 7aa18cfae654db2c35d1fc5c00a19cce048947773b112de8a727ab2ad066ca0e |

运行目录 `runs/docvqa-train-adaptive-dev20-5016`；选题及命令见 [实验方案](ADAPTIVE-DEV20-5016.md)。运行数据继续由 Git 忽略。

## 结论与下一步建议

C1 的有界调度、两类动作和真实裁剪链路通过工程验证；本批效果是“答案不变、增加成本”，没有准确率收益证据。它能减少固定查看的调用次数，但是否在更困难样本上获得更好的准确率/成本取舍尚不清楚。

保留当前结果与实现，不因没有改分就针对这两个案例修改提示词或评分。建议先收尾提交 C1，再冻结未参与调参的验证集子集，运行同清单 A/B/C，对比初答能力、纠正/退化、调用与成本。暂不急于增加 OCR 或更多循环；只有更广范围的失败分析表明具体工具缺口时再扩展。

English summary: All 20 questions completed with 17 finish and 3 crop decisions, 43 requests and 47,627 tokens. Every final answer equals its initial answer; EM remains 0.90 and ANLS 0.993889, with no corrections or regressions. The two non-exact answers involve a missing period and a B/R surname discrepancy on a degraded scan. All three crops reproduced correctly, though one clips the postcode line. This validates execution, not accuracy gains. Tokens are 2.49 times the internal initial-answer stage; no independent A/B run was performed. Preserve C1 and evaluate frozen A/B/C variants on held-out data before adding complexity.
