# DocVQA train pilot 5015

Status: five real single-pass requests completed and results verified offline on 2026-11-19.

Prepared on 2026-11-19. SP-DocVQA 1.0, original single-page task. Training annotation: `train_v1.0_withQT.json` (question types included).

- Images: downloaded by developer from [community mirror](https://huggingface.co/datasets/gamusa/docvqa-task1-spdocvqa/tree/main/images).
- Annotations: downloaded by developer from [official RRC portal](https://rrc.cvc.uab.es/?ch=17).
- ZIP CRC and complete gzip decompression passed; 12,767 regular PNG files extracted. All train/val/test image references resolve. Only train answers were used for input/reference validation.
- Local hashes establish this snapshot; no authoritative full-archive checksum was available to establish byte-for-byte equality with the official image archive.

## Files and hashes

| File | Bytes | SHA256 |
| --- | ---: | --- |
| spdocvqa_images.tar.gz | 8580231801 | `e7531f1598f6b85398f2f3c2e56ea0b565a314c6136c8fe82ff7cf9cc4dc4e98` |
| spdocvqa_qas.zip | 1713866 | `546be9fd4ed6aff9d5a76a5120a71738a010833fa71dc919d5b8ead8e65ad85d` |

Training annotation SHA256: `43387cf83475e60577c0081336b410f39d29dfc454320ded0f85e5c93a9e6436`.

## Selection

39,463 training questions over 10,194 image paths. Python 3.12.14, `random.Random(5015)`: group rows by image path, sample five paths from the sorted path list, then choose one question per path from rows sorted by numeric questionId, using the same RNG instance. Answers and model output do not affect selection. This is a page-coverage development check, not a representative benchmark.

| Order | Question ID | Image |
| --- | --- | --- |
| 1 | 40050 | `documents/qfwg0227_2.png` |
| 2 | 52752 | `documents/sqgn0020_1.png` |
| 3 | 36263 | `documents/ffng0227_7.png` |
| 4 | 42788 | `documents/rmwn0226_111.png` |
| 5 | 929 | `documents/gxpj0226_1.png` |

The selected five images were visually inspected and passed the existing image limits. Original image bytes and annotations are unchanged. Manifest contains no reference answers. Raw data, local provenance and manifests remain under ignored data/ and runs/ directories.

## Verified results

Run: `docvqa-train-pilot-5015`; requested/returned model: `deepseek-flash` for all five questions. Strategy: `single_pass`; thinking disabled, detail high, max_tokens 256, max_retries 0, timeout 60 seconds.

| Question ID | Model answer | ANLS | EM |
| --- | --- | ---: | ---: |
| 40050 | `$13,000.00` | 1 | 1 |
| 52752 | `Fastlane Discount Tobacco` | 1 | 1 |
| 36263 | `Washington University` | 1 | 1 |
| 42788 | `$7,150.00` | 0.888889 | 0 |
| 929 | `January 29, 2016` | 1 | 1 |

- Overall ANLS: **0.977778**; EM: **0.8**; denominator: all five frozen questions.
- Five calls reserved and completed; all finish_reason values are `stop`; no failed, abstained, unrun or uncertain samples. Stop reason: `finished`.
- Reported usage: 5,243 prompt + 25 completion = **5,268 tokens**; no unknown usage. Mean observed sample latency: **1.6522 s**; maximum: **2.195 s**. Monetary cost remains unestimated.
- Question 42788 asks for the total of Suggested UXL List. References are `7150.00`, `7,150.00`, and `7150`. The image shows a dollar sign and `7,150.00` in column E, row 14. The response preserves the correct amount but adds `$` relative to the closest reference: one character difference over nine characters gives ANLS 8/9 and EM 0. This is a formatting mismatch, with no observed amount-recognition error. References, predictions and metric rules remain unchanged.
- State checksum, frozen manifest, annotation/image/source hashes, saved predictions and independently recomputed report agree. Verification used local files only and made no further API requests.
- Manifest content hash: `f40c275d53d9367c441d717baf472b5a8a6f4a0253aae9cb3c2efe1c9d144ff0`. Full local artifacts: `runs/docvqa-train-pilot-5015/{state,predictions,report}.json` (ignored by Git).

These five training questions verify the end-to-end pipeline; they do not estimate full-dataset accuracy or demonstrate a benefit from crop/OCR/agent strategies. Next proposed step: a larger frozen training subset for baseline error analysis before strategy comparison; no additional requests have been scheduled or made.

## Reproduce after extraction

Extract annotation JSON files into `data/docvqa/annotations/` and the flat PNG archive into `data/docvqa/documents/`. Preserve the original archives. Freeze the recorded selection (use a new output path if it already exists):

```bash
uv run --locked python -m doclens.runner freeze --annotations data/docvqa/annotations/train_v1.0_withQT.json --image-root data/docvqa --sample-ids 40050 52752 36263 42788 929 --output runs/manifests/docvqa-train-pilot-5015.json
uv run --locked python -m doclens.runner run --manifest runs/manifests/docvqa-train-pilot-5015.json --image-root data/docvqa --run-dir runs/docvqa-train-pilot-5015 --max-calls 5
```

The run command above only preflights. Add `--execute` to make at most five billable requests. Then score offline:

```bash
uv run --locked python -m doclens.runner score --run-dir runs/docvqa-train-pilot-5015 --annotations data/docvqa/annotations/train_v1.0_withQT.json
```

## 中文状态

官方标注与社区镜像图片已下载、校验并解压，全部划分的图片引用存在；仅使用训练集抽样。五题清单已完成真实单次问答及离线核验：ANLS=0.977778、EM=0.8，5 次调用全部正常，共 5,268 tokens。唯一非满分题 42788 的金额正确，但答案包含参考答案未包含的美元符号；保留原预测和既定评分规则。这是训练集小规模工程试跑，不代表整体准确率。文件摘要、题号、顺序与来源见上表。原始数据和本地运行产物均不提交 Git。
