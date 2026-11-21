# DocLens

DocLens is a document question-answering project for MSBD 5015 — Artificial
Intelligence at HKUST. It explores visual understanding and targeted
re-reading with image and OCR tools.

A reusable single-image baseline, DocVQA JSON adapters, offline scoring and tests
are implemented, with bounded sequential batches and resumable experiment records.
Fixed region inspection and paired A/B scoring are implemented and tested offline;
a real smoke test and [50-question A/B comparison](docs/experiments/DEV50-5015-B-RESULTS.md) completed.
B used 139 calls, with 11 invalid localizations and no net score improvement.
Adaptive tool use is planned; the guides distinguish current functionality
from the target design.

## Documentation

- [English guide](docs/design/README.en.md)
- [中文说明](docs/design/README.zh-CN.md)
- [Data and offline evaluation / 数据与评分](docs/data/README.md)
- [Running experiments / 实验运行](docs/experiments/README.md)
- [Fixed region inspection B / 固定区域查看](docs/experiments/FIXED-INSPECTION.md)
- [Iteration notes and handoff / 迭代与交接](docs/ITERATIONS.md)

Both guides include requirements, feature status, setup instructions, a complete
example, architecture, evaluation and testing plans, troubleshooting, and
collaboration guidelines, with PNG diagrams and editable draw.io sources.

Current development: optional OCR candidate selection and targeted rereading are
implemented, with 133 offline tests passing. The local 15-image OCR preparation
is complete. The OCR-selection diagnostic showed no net EM gain and higher token
usage; see the [results](docs/experiments/OCR-SELECTION-RESULTS.md). See the
[OCR selection experiment](docs/experiments/OCR-SELECTION.md) and
[iteration handoff](docs/ITERATIONS.md) for current progress.
