# DocLens

DocLens is a document question-answering project for MSBD 5015 — Artificial
Intelligence at HKUST. It explores visual understanding and targeted
re-reading with image and OCR tools.

A reusable single-image baseline, DocVQA JSON adapters, offline scoring and tests
are implemented, with bounded sequential batches and resumable experiment records.
Fixed region inspection and paired A/B scoring are implemented and tested offline;
a real smoke test and [50-question A/B comparison](docs/experiments/DEV50-5015-B-RESULTS.md) completed.
B used 139 calls, with 11 invalid localizations and no net score improvement.
Bounded finish/crop decisions are implemented; the guides distinguish current functionality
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

Current development: bounded adaptive inspection (C1) supports finishing after an
initial answer or performing one crop and reread. All 157 offline tests pass;
the real C1 smoke test passed with a correct answer and a finish decision. A
[20-question development batch](docs/experiments/ADAPTIVE-DEV20-5016-RESULTS.md)
completed: 17 finish, 3 crop, and unchanged answers (EM 0.90, ANLS 0.993889).
See the [C1 guide](docs/experiments/ADAPTIVE-INSPECTION.md).
The optional OCR-selection variant showed no net EM gain and higher token usage
in its diagnostic; see [results](docs/experiments/OCR-SELECTION-RESULTS.md).

Latest [50-page validation results](docs/experiments/VAL50-ABC-5017-RESULTS.md):
A/B/C completed with EM 0.76 / 0.84 / 0.80 and ANLS 0.884762 / 0.920620 / 0.918367.
A used 50,042 tokens, B 190,695 and C 120,484. C used fewer tokens than B
but showed no within-run correction benefit. The results record the A rerun
after a connection failure, independent initial answers and comparison limits.

For a local replay of the completed VAL50 runs, run `uv run --locked python examples/replay_val50.py` and open `runs/demo/val50.html`. The [iteration notes](docs/ITERATIONS.md) list the required local data and case selection options.

The [paired C1/C2 evaluation](docs/experiments/PAIRED-VAL20-5018-RESULTS.md) summarizes the shared-answer experiment for the course report.

For optional live single-page QA, run `uv run --locked python examples/live_demo.py` and open the printed local URL. Choose a JPEG, PNG or WebP image, enter a question, and submit once to call the configured DeepSeek model. Stop with Ctrl+C.
