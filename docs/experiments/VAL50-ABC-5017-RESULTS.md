# I07 — VAL50-5017 完整结果 / Completed validation comparison

2026-11-22（Asia/Hong_Kong）。**A 在新目录补跑完成，现已具备同一 50 题的完整 A/B/C 对照。** 本文 A 主结果采用 `docvqa-val50-5017-a-rerun1`，保留首次中断记录及运行顺序偏离。核验仅离线执行，没有追加模型请求、改变提示词/评分或重写原始运行记录。

[冻结执行协议](VAL50-ABC-5017.md) · [冻结元数据](val50-5017.selection.json) · [迭代交接](../ITERATIONS.md)

## 最新完整对照：A 补跑核验

A 补跑于 2026-11-22 02:26:24–02:27:29（香港时间）执行；50 次请求全部返回，49 completed、1 abstained（47823），无 failed/not_run/needs_review，stop_reason=finished。模型均为 deepseek-flash；清单、配置、Python、源码与冻结 A 完全一致。拒答是有效终态，仍以全部 50 题为分母。

| 指标 | A 单次整页 | B 固定查看 | C1 自适应查看 |
| --- | ---: | ---: | ---: |
| 最终 EM | 38/50 = 0.76 | 42/50 = 0.84 | 40/50 = 0.80 |
| 最终 ANLS | 0.884762 | 0.920620 | 0.918367 |
| 请求 / 裁剪次数 | 50 / 0 | 150 / 50 | 105 / 5 |
| tokens | 50,042 | 190,695 | 120,484 |
| tokens 相对 A | 1.00× | 3.81× | 2.41× |
| 平均已记录每题耗时 | 1.294 秒 | 4.820 秒 | 2.983 秒 |
| 拒答数 | 1 | 1 | 0 |

B−A：EM +8 个百分点、ANLS +0.035857；C−A：EM +4 个百分点、ANLS +0.033604。它们是本批独立运行的结果差异，不能直接称为工具带来的因果增益。B/C 自身初答→最终的变化仍分别为 41→42 和 41→40；详见后文。

按 EM 配对：B 相比 A 有 4 题从非精确变精确、0 题从精确变非精确；C 相比 A 为 4 题改善、2 题下降。报告中的 corrections/regressions 在这里是跨运行差异，不等于同一次推理的纠错/误改。

| 题号 | A | B/C 最终及差异来源 |
| --- | --- | --- |
| 63864 | `2 or more eggs`，EM 0 | 双方 `2 or more`，EM 1；B 经重答缩短，C 初答已精确 |
| 47823 | `UNKNOWN`，EM 0 | 双方 `(261 AND 310)`，EM 1；B/C 初答已精确，主要差异发生在使用工具前 |
| 56301 | `9 mg`，EM 0、ANLS 0.6 | 双方 `10 mg`，EM 1；B/C 初答已精确，不能算裁剪纠正了 A |
| 41686 | `Pinnacle system`，EM 0 | 双方 `All Pinnacle system instrumentation`，EM 1；B 经重答补全，C 初答已精确 |
| 62358 | 带句点的建筑名，EM 1 | B 保持精确；C 初答就省去句点，最终 EM 0、ANLS 0.923077 |
| 40714 | `Assistant Director`，EM 1 | B 保持精确；C 初答就附带部门/机构，最终 EM/ANLS 0 |

57248 是另一项必须保留的差异：A 和 C 最终同为 `'Ozone bleaching' technology`（EM 0、ANLS 0.964286），B 最终仅单引号（EM/ANLS 0）。因此“B 相比 A 无 EM 退化”不代表没有答案质量退化。62139 的 A/C 均误答相邻图例，B 拒答，三者同为 0 分。

A 与 B 初答有 5 题字符串不同，与 C 初答有 7 题不同。在相同初答提示词与配置下仍存在输出差异；单次运行不能分离策略作用与生成波动。不能选择 B/C 较好的初答替代独立 A，也不根据本轮成绩重跑挑选结果。

A tokens 为 prompt 49,780 + completion 262；prompt cache hit/miss=42,100/7,680。A 是后执行的补跑，缓存命中更高；实际顺序为 A 中断→B→C→A 补跑，故延迟/金额不能当作纯算法对照。三组完整运行共 305 次响应、361,221 已知 tokens，另有旧 A 的 1 次未知结果/用量预留：累计 306 次预留。未知用量不能按零成本记。

结论：B 在本批最终得分最高，也最耗 tokens；C 比 B 少 36.8% tokens，但没有自身纠错收益；A 最省资源。小样本独立单次实验不支持统计显著性或总体最优结论。保留本轮冻结结果，下一步先整理提交，再评审答案可靠性检查和演示范围；如修改策略，应以新的未参与修改样本确认效果。

### 补跑核验与新配对产物

- 所有配置、源码、清单和 50 张原图校验通过；A 保存的 predictions/report 在临时副本重算后完全一致。
- B/C 在副本中以 A 补跑为基线重算，除 paired_baseline 外均与原报告一致；预测文件不变。原始 B/C 报告仍绑定旧失败 A，不作为完整对照入口。
- 新报告位于本地忽略目录 `runs/analysis/docvqa-val50-5017-complete/`：A/B/C 各自 predictions.json、report.json；analysis.json 记录源产物摘要、基线身份与限制。它们是离线派生产物，没有 state.json，不用于恢复运行。
- 本次原 A、补跑 A、B、C 共 12 个原始 JSON 文件摘要未变；冻结 selection 和源码未改。先前 55 个裁剪已核验，本次未因补跑 A 重做视觉标注或源码测试。

补跑 A 原始产物 SHA256：

| 文件 | SHA256 |
| --- | --- |
| state.json | `029278b3186ec1fae1ea1d00d957c9bbe4396aeaffcf8a61024dfff5665c790c` |
| predictions.json | `a8c8b841a357f57a3893c388a90cf5fef994473b1bcd4a4584872f062c1041af` |
| report.json | `9db20de3f95e3e6f27575e51eec2664d9363dcb07e25f999459bde0e0091349a` |

## 1. 完整性与协议偏离

以下说明首次运行与异常现场；补跑后的主结果见上方。原 A 不是本文完整对照的基线。同一 50 题 val 清单，seed=5017。三组配置、清单与源码摘要均符合冻结元数据。

| 运行 | 记录状态 | 请求预留 / 已收到响应 | 可用于效果分析 |
| --- | --- | ---: | --- |
| A | 第一题 connection_unknown / needs_review，49 题 not_run | 1 / 0 | 不可作为完整独立基线 |
| B | 49 completed、1 abstained，finished | 150 / 150 | 全 50 题，包括拒答 |
| C | 50 completed，finished | 105 / 105 | 全 50 题 |

A 在首题约 5.067 秒后发生连接异常，无 HTTP 状态或模型响应；无法据此确认请求是否抵达远端、是否计费，也不能确定是网络、平台或账号原因。B/C 随后正常返回不能反推出 A 的具体故障原因。

实际在 A 中断后继续执行了 B/C，与原协议“中断后先停止核查”的顺序要求不一致。保留这一偏离及原始记录；B/C 自身 initial→final 和相互比较仍可分析，独立 A 后续已按记录补齐，见上方完整对照。

**A 的保存报告 ANLS=EM=0 是缺失答案按全清单记零的结果，不代表模型答错了 50 题。** B/C 原报告与该 A 配对产生的 42/40 次“纠正”不构成能力提升证据。本次不覆盖这些派生报告，读者应以此完整性说明为准。

## 2. 准确率与自身初答变化

EM 为精确匹配率；ANLS 为按字符编辑距离计算的软匹配分数。沿用冻结规则：EM 只转小写并去首尾空白，ANLS 只转小写；不临时消除标点、内部重复空格或额外描述。所有分母均为 50。

| 指标 | B 固定查看 | C1 自适应查看 |
| --- | ---: | ---: |
| 初答 EM | 41/50 = 0.82 | 41/50 = 0.82 |
| 最终 EM | 42/50 = 0.84 | 40/50 = 0.80 |
| 初答 ANLS | 0.899310 | 0.919081 |
| 最终 ANLS | 0.920620 | 0.918367 |
| 自身 EM 变化 | +0.02 | −0.02 |
| 自身 ANLS 变化 | +0.021310 | −0.000714 |
| 非精确初答→精确最终 | 3/9 | 0/9 |
| 精确初答→非精确最终 | 2/41 | 1/41 |
| 裁剪成功 | 50/50 | 5/5 |
| 非法坐标、未决请求 | 0、0 | 0、0 |

B/C 的初答字符串有 8 题不同：56555、63864、5518、62358、47823、40714、56301、41686。两者初答 EM 同为 41，不意味着答对的是同一批题。

最终字符串只有 4 题不同：57248、62358、62139、40714。最终 EM 差异来自 62358、40714，均为 B 精确、C 非精确；**这两个差异在初答时已经存在，不能归因为 B 裁剪纠错。** B 的三次纠正只是追上 C 在这些题上已经正确的初答。B 最终 ANLS 比 C 高 0.002253；50 题、单次运行的差异不支持总体或显著性优劣结论。

## 3. 变化案例与证据审阅

“纠正/退化”首先指冻结指标变化，不自动等同于语义正确/错误或证据质量变化。

| 题号 | 观察 | 解释 |
| --- | --- | --- |
| 63864 | B：`2 or more eggs` → `2 or more`，EM 0→1 | 数量未变，去掉多余对象词；局部包含完整相关行 |
| 5518 | B：机构全名＋括号附属说明 → 机构全名，EM 0→1 | 答案范围更合适；裁剪仅包含 C.E.E.R 缩写而不含全名，不能归因为局部提供了完整答案证据。重答同时接收整页 |
| 41686 | B：`Pinnacle system` → `All Pinnacle system instrumentation`，EM 0→1 | 答案实体范围更完整，局部覆盖对应段落 |
| 56555 | B：`Total Respondents` → `Base - Total Respondents`，EM 1→0 | 多了行标签；ANLS 降至 0.708333，不能解释为统计对象改变 |
| 57248 | B：`Ozone bleaching` → 单个字符 `'`，EM 1→0、ANLS 1→0 | 局部完整，但重答内容失效；响应 finish_reason=stop、completion_tokens=1，非 max_tokens 截断。现有非空/stop 校验未拦住该情况 |
| 57248 | C：`Ozone bleaching` → `'Ozone bleaching' technology`，EM 1→0、ANLS 1→0.964286 | 局部完整，核心答案仍正确；引号/空格/描述与参考组合不完全匹配，是格式/范围退化 |
| 62139 | B：`Professional Bldg.` → `UNKNOWN`；C 保留前者并 finish，双方最终 0 分 | 原页图例 #90 是 WOMEN'S GYM，Professional Bldg. 对应相邻 #91。B 裁剪落在 #49–55 附近，未覆盖目标条目；C 未识别需要复查 |
| 62358 | B 保留建筑名中的句点；C 省去句点并 finish | B EM=1；C EM=0、ANLS=0.923077，主要是格式差异 |
| 40714 | B 回答 `Assistant Director`；C 加上部门、机构名称并 finish | 图上存在这些额外内容，但超出参考答案范围，C ANLS 因字符串长度差异为 0；不是凭空生成机构 |

其余双方最终非精确题包括：5416（参考日期内部双空格）、14993（破折号形式）、56268（Schedule 11 后附 Provisions）、58647（警示语的截取范围）、321（标题多出 for 与句点）。这些说明严格匹配分数同时受阅读准确性、回答范围和格式影响。保留官方风格指标，同时报告定性原因；不依据本批答案修改主评分口径。

所有 55 个裁剪均按保存的坐标重建并校验摘要。人工检查涵盖全部 EM 纠正/退化案例、C 的全部 5 个裁剪及部分错误题；没有对 B 全部 50 个裁剪作完整性标注，不报告 B 全集证据覆盖率。

## 4. C 的决策效果

- 45 finish、5 crop；5 次重答均正常返回。
- 全部 9 道初答非精确匹配题均 finish；全部 5 道 crop 题的初答已精确匹配。
- crop 题为 57248、56073、64278、56301、45157；最终 4 题仍精确，57248 是上述格式退化。crop 组最终 ANLS=0.992857；finish 组 EM=36/45、ANLS=0.910090。
- 5 个局部中，57248、56073、64278、56301 覆盖相关证据；45157 的年份在局部下沿被明显截断，但最终仍答对。不能用最终正确反推局部充分，也无法排除整页对重答的贡献。
- “9 道非精确全部 finish”不是“9 道语义错误均漏检”：其中多道是格式/范围问题。不过 62139 确有相邻条目混淆，C 同样 finish，显示目前自评未可靠捕捉该类阅读错误。

本批没有观察到 C 的纠错收益，也不能证明让所有 finish 题裁剪就一定会改善。B 在 62139 上也选错了位置。下一轮若修改决策规则，需要新的未参与修改的数据验证，不能在本批反复调参后宣称保留集收益。

## 5. 调用与用量

| 阶段 / 指标 | B | C |
| --- | ---: | ---: |
| 初答请求 / tokens | 50 / 50,049 | 50 / 50,061 |
| 定位或决策请求 / tokens | 50 / 68,330 | 50 / 63,410 |
| 重答请求 / tokens | 50 / 72,316 | 5 / 7,013 |
| 总请求 | 150 | 105 |
| prompt / completion tokens | 189,116 / 1,579 | 119,789 / 695 |
| 总 tokens | 190,695 | 120,484 |
| prompt cache hit / miss | 12,800 / 176,316 | 52,596 / 67,193 |
| 平均已记录每题耗时 | 4.820 秒 | 2.983 秒 |
| 已记录每题耗时之和 | 240.983 秒 | 149.152 秒 |

B/C 每次返回模型均为 deepseek-flash，用量完整。C 相比 B 少 30% 请求、约 36.8% tokens；本次记录的平均耗时低约 38.1%。固定执行顺序与 C 更高的缓存命中影响速度及费用，不把这些数字等同于算法固有加速或金额节省。未提供账单价格，不估算人民币。

C 总 tokens 约为其自身初答阶段的 2.41 倍：即使 90% 的题 finish，每题仍有一次决策请求。此阶段内对比不替代独立 A 运行。

原始 A 另有 1 次未知结果/未知用量的预留，不能按 0 成本计；补跑前共预留 256 次、收到 255 次响应，补跑后的总量见上方。

## 6. 离线核验与可复现性

- A/B/C 状态完整性校验通过，manifest/config/config_hash/code_hash 与冻结元数据一致；50 张原图预检通过。
- 三组状态复制到临时目录后重算 predictions/report，与原始文件内容一致。B/C 仍使用原失败 A 重算，仅验证确定性，不认可该配对的效果解释。
- 全部 B50+C5 裁剪的像素框、输出图片摘要与轨迹一致。
- 未修改推理、提示词、指标、依赖、冻结 selection 或原始运行文件。源码摘要仍为 `583cb85c3717d3100da966cd03dcbd30d48c589ab083d1a7f78c236ced182d13`。
- 本轮没有重跑 157 项源码测试；该版本先前已通过，本次执行的是状态、输入、裁剪、评分与文档核验。

原始产物 SHA256（`runs/docvqa-val50-5017-{a,b,c}/`，本地忽略目录）：

| 运行 | 文件 | SHA256 |
| --- | --- | --- |
| A | state.json | `ae01669e72433de0763dc54b7cd77a7ced48e91cfbea9e9c5f82f633f0bcaf8d` |
| A | predictions.json | `eb7e87cb966d03591d60f1c71f7de41fce6803c792cb25814b37376376a660f2` |
| A | report.json | `983007d8db183a258a44b2f11d82d1b0e1cfb8913e7c80cda8358e425dd0a07c` |
| B | state.json | `36856d143903c0e6163265cfd0970a9801e80147d38dbf786f24ae79b1fc00cc` |
| B | predictions.json | `2cd45f307839f0512625ec8c2375f6a499fcbd5d31c00cf15d82154f5790265a` |
| B | report.json | `fe6963f6e5f11cf5b0f571b5cee2cb00aebd37d56ae8742d70a1280974523b33` |
| C | state.json | `a114909989334a9df27dc4ad40bad4140df473a4a765af146dfb2b0cdb2b499f` |
| C | predictions.json | `1711e588abd0e74ad0c466e2c7dbab96eb8987f5f323cdadc166fa43199a71e3` |
| C | report.json | `06e8a5006a4420f419e9ecfc4f56b62c84dda7405c5bf9f90a141b888a422cc5` |

## 7. A 的恢复方案（已执行，保留操作记录）

**以下命令已完成，不需再次运行。补跑结果及重新配对的报告见本文顶部。**

2026-11-22 记录协议补充：因首题连接异常、整组无有效答案，建议以完全相同的 50 题、源码与配置在新目录完整运行一次 A，额外上限 50 次请求。保留旧 A 的不明请求，不修改其状态，不挑选两次运行的较优答案。B/C 沿用现有结果，不额外调用。

这里已经查看过 B/C 结果，因此明确记录顺序偏离；恢复仅修补执行缺失，不能修改策略、样本或评分。`--resume` 会跳过旧 A 的 needs_review 终态，即使补完其余 49 题也不是完整 50 题基线，因此不使用该方式冒充完整恢复。

在仓库根目录先预检（不计费）：

```bash
uv run --locked python -m doclens.runner run \
  --manifest runs/manifests/docvqa-val50-5017.json \
  --image-root data/docvqa \
  --run-dir runs/docvqa-val50-5017-a-rerun1 --max-calls 50
```

预检通过后由开发者手动运行（会计费，最多 50 次）：

```bash
DEEPSEEK_MODEL=deepseek-flash DEEPSEEK_BASE_URL=https://api.deepseek.com \
uv run --locked python -m doclens.runner run \
  --manifest runs/manifests/docvqa-val50-5017.json \
  --image-root data/docvqa \
  --run-dir runs/docvqa-val50-5017-a-rerun1 \
  --max-calls 50 --execute
```

确认 finished、50 completed/abstained/failed 且无 not_run/needs_review 后评分；如果再次中断，保留现场并先核查，不反复新建运行重试。

```bash
uv run --locked python -m doclens.runner score \
  --run-dir runs/docvqa-val50-5017-a-rerun1 \
  --annotations data/docvqa/annotations/val_v1.0_withQT.json
```

已在独立分析位置保存与现有 B/C 的配对差异，保留全部原始报告；没有以 B/C 初答冒充独立 A。下一项工作是整理本轮提交，再评审决策/答案可靠性改进或演示与课程报告的范围。

## English summary

The unchanged-config full A rerun completed: 50 responses, 49 completed and one abstention, EM 0.76 and ANLS 0.884762. B/C final EM is 0.84/0.80 and ANLS 0.920620/0.918367, using 190,695/120,484 tokens versus A's 50,042. Original failed A artifacts are retained; the completed comparison uses `docvqa-val50-5017-a-rerun1` only. Rescored paired reports are saved separately under `runs/analysis/docvqa-val50-5017-complete/`; original B/C reports still reference the failed A and must not be interpreted as the complete comparison.

B has four EM wins and no EM losses against A; C has four wins and two losses. These independent-run differences are not causal tool gains: B/C initially matched references on some questions where A failed. Within-run EM remains 0.82→0.84 for B and 0.82→0.80 for C. C's single regression is primarily formatting, but all nine initially non-exact C answers finished and all five cropped answers were initially exact. Adaptive correction benefit was not observed.

A failed first, then B and C ran, followed by the unchanged A replacement. This recorded protocol deviation, independent generations, answer scope/format, cache differences and the small single-run sample limit general conclusions. All original artifacts and frozen source/configuration were preserved; verification and re-pairing made no API requests. Next: review and commit the experiment records, then decide the next bounded implementation or demonstration task.
