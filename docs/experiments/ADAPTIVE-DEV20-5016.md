# I06.2 — C1 新训练页面开发实验 / 20 questions, seed 5016

2026-11-21：C1 单题链路核验通过；本批 20 题已冻结并预检，无新增 API 调用。代码、提示词、模型参数和评分规则保持 I06.1 不变。当前分支 `feat/adaptive-inspection`；真实批量运行已完成并核验：17 finish、3 crop、43 次请求；初答/最终 EM 均为 0.90、ANLS 均为 0.993889，全部答案不变。见 [结果分析](ADAPTIVE-DEV20-5016-RESULTS.md)。

## 目的与选择约定

检验 C1 在新的开发页面上是否遵循动作协议、是否自然使用 crop、何时结束，以及追加查看产生的纠正/退化和代价。本批只运行 C；其初答提供同次运行内的单次回答参照，不是独立 A/B/C 对照，也不能回答未执行裁剪时的反事实收益。

- 来源：SP-DocVQA train，标注摘要与 [DEV50](DEV50-5015.md) 一致；不读取或选择验证集。
- 排除 pilot 的 5 张页面及 DEV50 的 50 张页面上的全部问题。此前 15 题诊断和 30614 单题都包含在 DEV50 中，一并排除。
- 从剩余 **10,139** 个排序后的页面路径中，使用 Python 3.12.14、`random.Random(5016)` 抽 20 页；再用同一 RNG 从每页按数字 questionId 排序的问题中选一题。
- 不按答案、题型、模型表现或人工难度挑题；不因后续表现不好更换样本。每页等概率，不等于全部问题等概率。
- 抽样结果、排除页面、输入摘要、源码及决策提示词摘要记录于 [selection metadata](adaptive-dev20-5016.selection.json)，不含问题正文、参考答案或密钥。
- 已检查 20 个不同页面，图片内容摘要互不重复，且与此前 55 页没有相同图片内容摘要；这不排除不同扫描件的语义重复。
- 20 图总字节数 14,948,862；宽 891–2,282 px、高 419–2,294 px，全部通过预检。这不是完整人工图像质量标注。
- 抽样完成后统计题型：layout 9、form 8、table/list 3、handwritten 2、figure/diagram 2，标签可重叠，仅作描述。

清单摘要：`8a5825a44afdd4acb03d7a1a520796bae4d7d26d89bffcad4e732c33ecb3825d`。
源码摘要：`583cb85c3717d3100da966cd03dcbd30d48c589ab083d1a7f78c236ced182d13`，与已核验单题相同。

## 运行

在仓库根目录执行；清单已在本机生成。先预检，无账号/模型请求/运行状态写入：

```bash
uv run --locked python -m doclens.adaptive run \
  --manifest runs/manifests/docvqa-train-adaptive-dev20-5016.json \
  --image-root data/docvqa \
  --run-dir runs/docvqa-train-adaptive-dev20-5016 \
  --max-calls 60
```

真实执行（会上传图片、问题、初答及可能的局部图并产生 API 费用）：

```bash
uv run --locked python -m doclens.adaptive run \
  --manifest runs/manifests/docvqa-train-adaptive-dev20-5016.json \
  --image-root data/docvqa \
  --run-dir runs/docvqa-train-adaptive-dev20-5016 \
  --max-calls 60 --execute
```

离线评分：

```bash
uv run --locked python -m doclens.adaptive score \
  --run-dir runs/docvqa-train-adaptive-dev20-5016 \
  --annotations data/docvqa/annotations/train_v1.0_withQT.json
```

正常全部完成时使用 40–60 次请求；最多 60 次，不代表 token 或金额上限。60 为每题三次的完整容量，可满足决策前预留重读额度的规则。API/输入/保存错误可能提前停止；不要以请求次数不足 40 直接判定预算故障。

同一代码、输入、配置及预算下可追加 `--resume`；不会重新请求不明调用或重跑已终止题目。新尝试用新目录，不能覆盖、删除或拼接旧记录。不同策略与数据使用独立目录。

## 事先确定的分析口径

1. 调用与动作：初答/决策/重答次数，finish/crop 数量、无效动作、工具失败及未知请求。
2. 回答：全部 20 题为分母，分别报告初答/最终 EM 与 ANLS、纠正及退化的题号和分母。
3. finish 组：检查初答错误却结束的案例；不能仅凭终止推断答案可靠，也不能证明额外裁剪本来一定有用。
4. crop 组：分别核查选区是否完整、重答有无改善/误改、失败时是否保留初答；动作有效不等于工具观察有效。
5. 用量：决策开销也计入总量，按阶段统计 tokens、请求数、用量缺失和已记录耗时。不将 C 的初答耗时直接当作独立 A 实验的端到端时间。
6. 不要求一定出现 crop。若全 finish，如实记录；不为制造工具调用临时更换样本或提示词后混算结果。

本批是训练集开发数据，20 题不足以说明整体准确率。模型选择动作使分组难度不同，不用 finish/crop 组准确率差异声称因果收益。先分析后决定是否调整策略或增加 OCR，再冻结独立验证集做 A/B/C 比较。

## 在另一台机器复现清单

先按数据说明准备同版图片和标注，再运行以下纯本地代码。已有清单只核对，不覆盖；断言不通过时停止排查，不换题。

```bash
uv run --locked python - <<'PYCODE'
import json
import platform
import random
from collections import defaultdict
from pathlib import Path
from doclens.data.manifest import file_hash, freeze_manifest, load_manifest, preflight
from doclens.storage import content_hash

spec = json.loads(Path("docs/experiments/adaptive-dev20-5016.selection.json").read_text())
annotations = Path(spec["annotation_path"])
assert platform.python_version() == spec["python_version"]
assert file_hash(annotations) == spec["annotation_sha256"]
data = json.loads(annotations.read_text())
assert (data["dataset_name"], data["dataset_split"]) == ("SP-DocVQA", "train")
excluded_ids = set(spec["excluded_sample_ids"])
excluded = {row["image"] for row in data["data"] if str(row["questionId"]) in excluded_ids}
assert sorted(excluded) == spec["excluded_image_paths"]
groups = defaultdict(list)
for row in data["data"]:
    if row["image"] not in excluded:
        groups[row["image"]].append(row)
assert len(groups) == spec["eligible_page_count"]
rng = random.Random(spec["seed"])
pages = rng.sample(sorted(groups), spec["sample_count"])
ids = [str(rng.choice(sorted(groups[p], key=lambda r: int(r["questionId"])))["questionId"])
       for p in pages]
assert ids == spec["sample_ids"]
output = Path(spec["manifest_path"])
manifest = (load_manifest(output) if output.exists() else
            freeze_manifest(annotations, Path("data/docvqa"), ids, output))
assert content_hash(manifest) == spec["manifest_hash"]
preflight(manifest, Path("data/docvqa"))
print("Verified 20 frozen inputs; no API requests.")
PYCODE
```

重建清单不意味着模型输出可确定性重现。记录中的源码/提示词摘要用于辨识本次策略；若代码改变，须视为新版本实验，不能续跑旧状态。

English summary: A new 20-page training development subset is frozen with seed 5016, excluding all 55 pilot/DEV50 pages. Selection uses no answers, scores or difficulty filters. Inputs, order and hashes are recorded; preflight passes with no API calls. Run C1 with a 60-call cap, then score offline. Normal execution uses 40–60 calls. Analyze both premature finishes and ineffective/harmful crops, including decision overhead; do not force tool usage or treat this development set as held-out evidence. The real batch is verified: 17 finish, 3 crop, 43 calls, unchanged EM 0.90 / ANLS 0.993889; see [results](ADAPTIVE-DEV20-5016-RESULTS.md).
