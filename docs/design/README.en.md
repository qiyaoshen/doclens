# DocLens usage and architecture guide

> I08: New B/C runs reject quote-only rereads and retain the initial answer as limited. Legacy scoring is preserved; 160 offline tests pass, with no new real experiment. This does not verify facts and cannot accept a legitimate quote-only reread. See [handoff](../ITERATIONS.md).

> I07: The A rerun completed; all 50-question A/B/C results are verified: EM 0.76/0.84/0.80, ANLS 0.884762/0.920620/0.918367. Independent initial-answer differences are not causal tool gains; the failed A is retained. See [complete results and limitations](../experiments/VAL50-ABC-5017-RESULTS.md).

> I06.1: C1 supports one finish/crop decision after the initial answer, with at most three calls and one crop. All 157 offline tests pass; the real smoke test passed (correct date, finish, two calls). The [20-question batch](../experiments/ADAPTIVE-DEV20-5016-RESULTS.md) completed: 17 finish, 3 crop, unchanged EM 0.90 / ANLS 0.993889. OCR routing and repeated adaptive loops remain planned. See [C1 instructions](../experiments/ADAPTIVE-INSPECTION.md).




[中文](README.zh-CN.md) · [Editable diagrams (English, three pages)](doclens.en.drawio) · [Chinese diagrams](doclens.zh-CN.drawio)

Navigation: [Requirements](#project-goals-and-requirements) · [Status](#feature-status) · [Quick start](#quick-start) · [Example](#complete-example) · [Architecture](#module-responsibilities-and-boundaries) · [Current layout](#current-repository-layout) · [Troubleshooting](#troubleshooting) · [Collaboration](#team-and-collaboration)

## Status and reading guide

This document covers **current usage and the target design**. Current implementation is recorded in [I03 iteration notes and handoff](../ITERATIONS.md).
Single-image, single-request QA now uses reusable modules in `src/doclens/`, preserving `baseline.py` and adding offline unit/regression tests.
The initial example is historical; the developer also completed one real I03 request on the synthetic image, with persistence and scoring verified in the handoff notes. I02 adds original single-page DocVQA adapters, reference isolation and offline ANLS/EM reports; see [data and scoring](../data/README.md).
I03 adds frozen manifests, sequential baseline batches, call caps, atomic state/recovery and manifest scoring; see [experiment commands](../experiments/README.md).
[B fixed inspection](../experiments/FIXED-INSPECTION.md) is implemented and tested offline; the real smoke test and [50-question comparison](../experiments/DEV50-5015-B-RESULTS.md) completed. B scored ANLS 0.862167 / EM 0.80, with 39 completed inspections and 11 invalid-coordinate fallbacks; no net score gain was observed. Local OCR and optional candidate selection are implemented; C1 bounded decisions are implemented; OCR routing, repeated loops and the demo remain planned. The five-question pilot and a [50-question training baseline](../experiments/DEV50-5015-RESULTS.md) completed; the latter scored ANLS 0.868 and EM 0.82. Complete held-out A/B/C results and the A replacement-run explanation are available in I07 above.

Open a `.drawio` file in draw.io / diagrams.net and switch between its three page tabs:
1. Core architecture;
2. Three answering strategies: main flows;
3. Batch experiments and offline evaluation: main flow.

The three PNG diagrams below display directly in this guide; click an image to open it at full resolution.
The linked `.drawio` files remain the editable sources. Re-export the PNGs after changing a source diagram.

Rectangles represent modules or processing, diamonds represent runtime conditions, and cylinders represent records.
Blue denotes processing; yellow, decisions/control; orange, tools; purple, data; red, exceptions/limits;
green, final outputs; and gray, external services. An arc at a wire crossing means **no junction**.
The architecture diagram shows major dependencies and data transfer; two-way arrows combine requests and returns.
Diagram 2 separates A/B/C into columns and shows only the main flows and C's tool loop. Select one strategy per run.
Input validation, budget controls, exception exits and logging are documented below rather than drawn as individual nodes.

## Project goals and requirements

DocLens is for people extracting information from single-page documents and developers comparing document-QA methods.
A user provides one image and a natural-language question and receives a short answer. Planned versions also expose
candidate evidence regions and execution traces. For example, given a meeting notice and “What is the meeting date?”,
the system locates the date in the document instead of requiring the user to search through it.
The project is not limited to receipts or reimbursements and does not promise business approval or verification.

The research goal is to compare single-pass answering, fixed inspection and adaptive tool use, measuring whether
additional inspection improves answers at an acceptable time and cost. The engineering goal is a reproducible,
evaluable and demonstrable document-QA project. Accuracy improvement is a hypothesis; negative findings should also be reported.

| Requirement | Acceptance criterion | Stage |
| --- | --- | --- |
| Single-image QA | Given a valid image and nonempty question, make one model request and output an answer with request metadata | Current baseline |
| Local input checking | The sample passes `--dry-run`; invalid formats, oversized files and empty questions are rejected before requests | Current baseline |
| Comparable strategies | Run A/B/C with the same fixed manifest and model settings, recording all extra calls and states | Planned |
| Traceable adaptive inspection | Expose actions, original-image regions, observations and termination reasons without exceeding configured budgets | Planned |
| Reproducible evaluation | Isolate references from inference; save configuration, manifest and predictions; report accuracy and cost metrics | Planned |
| Understandable presentation | Display question, answer, candidate regions and trace; make insufficient evidence and execution limits explicit | Planned |

Acceptance emphasizes correct execution and traceability. No minimum ANLS improvement or cost reduction has been set.
The initial scope is single-page document images. Direct PDF input, multi-page/cross-document reasoning, model training
and business approval are outside the current scope.

## Feature status

| Feature | Current status |
| --- | --- |
| JPEG / PNG / WebP input and nonempty-question validation | Implemented |
| File/dimension limits and local `--dry-run` | Implemented |
| Single request to the official DeepSeek endpoint | Implemented; initial connection test and one real I03 synthetic-image run verified |
| JSON answer, model, finish reason, latency and usage | Implemented; terminal output |
| Automatic persistence, batch scheduling and recovery | Sequential baseline runs, call caps and conservative recovery implemented; concurrency and global token/money caps planned |
| Region localization, crop/resize and OCR | Localization, strict region validation and crop/resize implemented; real single-question integration verified; local OCR and optional candidate selection implemented |
| B fixed inspection and C adaptive tool loop | B implemented; C1 finish/crop implemented with per-call budgets/persistence/recovery; repeated C loops planned |
| DocVQA preparation, ANLS/EM scoring and comparison reports | JSON adapters, isolated references and offline single-pass scoring implemented; frozen manifests implemented; 50-question development baseline and case review verified; within-B revisions and A/B paired reports implemented; 50-question B verified with no net score gain; held-out A/B/C evaluation verified; replacement A and independent-generation limitations documented |
| Candidate-region and trace demo | Planned |
| Automated unit and regression suites | 157 offline tests passing, including C decisions, OCR selection, crop/tool, per-call recovery and paired-scoring tests |

Current limits are **at most 20 MiB** and **at most 8192 pixels per side**. Validation uses file content, not just the extension.
The program reads single images, not PDFs/multi-page documents. Optional local OCR preparation uses Tesseract; the single-pass baseline remains image-based.

## Quick start

Commands below target a macOS terminal. If the repository is already cloned, enter it and skip the clone step.
The locally verified Python version is 3.12.14; `.python-version` selects the 3.12 series and `uv.lock` records exact dependency versions.
The baseline calls a cloud model and does not require a local GPU.

### 1. Prepare Git and uv

Check that Git is available with `git --version`. If uv is missing, use its
[official installation instructions](https://docs.astral.sh/uv/getting-started/installation/):

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Open a new terminal afterward and check `uv --version`. These are first-time setup steps, not steps to repeat for every run.

### 2. Clone and install dependencies

This is a private repository: obtain access first. The following clone command requires GitHub SSH authentication on your machine.

```bash
git clone git@github.com:qiyaoshen/doclens.git
cd doclens
uv sync --locked
```

`uv sync --locked` synchronizes from the lockfile and fails if it is inconsistent with project configuration instead of silently updating it.
This also installs `src/doclens/` in editable mode: source edits need no reinstall; entry-point or dependency changes require another sync.
The first run may download Python and dependencies; see [uv locking and syncing](https://docs.astral.sh/uv/concepts/projects/sync/).
In PyCharm, select the repository's `.venv/bin/python` and set the working directory to the repository root.

### 3. Check the input locally first

This command needs no API key, does not read `.env`, and makes no model request:

```bash
uv run --locked python baseline.py --image examples/sample_document.png --question "What is the meeting date?" --dry-run
```

Expected output:

```text
Image OK: 1000 x 500. Question OK. No API request made.
```

This verifies local input and startup, not account permissions, balance or API connectivity.

### 4. Configure model access

Create your local `.env` from the [configuration template](../../.env.example).
This command copies only when the file is absent, preserving existing settings:

```bash
if [ ! -e .env ]; then
  cp .env.example .env
fi
```

Edit `.env` and enter your own API key. The template deliberately leaves the key empty; never put a real key in `.env.example`.

| Environment variable | Required? | Default and meaning |
| --- | --- | --- |
| `DEEPSEEK_API_KEY` | Required for a model request | No default; unnecessary for dry-run |
| `DEEPSEEK_BASE_URL` | Optional | `https://api.deepseek.com`; the code also allows its `/v1` address and rejects other providers |
| `DEEPSEEK_MODEL` | Optional | `deepseek-flash`, the current code default and model used in the historical connection test |

The script reads `.env` beside itself; existing system or PyCharm environment variables take precedence.
`.env`, `.venv/` and `.idea/` are ignored; `.env.example` belongs in version control.
This template supports the current DeepSeek baseline; other-provider adapters are not implemented.

### 5. Ask one question

The following command uploads the image and question and makes one billable request. Run it manually after configuration:

```bash
uv run --locked python baseline.py --image examples/sample_document.png --question "What is the meeting date?"
```

The code currently fixes thinking to disabled, output to at most 256 tokens, `detail=high`, request timeout to 60 seconds,
and `max_retries=0`. These are not environment-variable settings.
JSON goes to stdout and diagnostics to stderr; no result file is saved automatically.
After a timeout, check provider usage before deciding whether to retry.

## Complete example

**Input image:**

![Synthetic DocLens meeting notice](../../examples/sample_document.png)

**Question:** `What is the meeting date?`

**Expected answer:** `2026-11-20`

The output below comes from an earlier real connection test supplied by a project member and is saved as
[example JSON](../../examples/sample_response.json). It was not generated by a new API request during this documentation update
and is not a DocVQA benchmark. Wording, latency, usage and provider fields may vary between runs.

<details>
<summary>Expand the complete JSON output</summary>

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

| Output field | Meaning |
| --- | --- |
| `requested_model` | Model requested by configuration |
| `returned_model` | Identifier returned by the provider; may be an alias rather than a fixed weights version |
| `answer` | Model text, which can be wrong; `UNKNOWN` means it could not determine an answer |
| `finish_reason` | `stop` usually means normal completion, not correctness; inspect other values for truncation or other conditions |
| `latency_seconds` | Current baseline timing from before client initialization until response receipt, excluding local image checking/encoding |
| `usage` | Raw token usage from the API, or null if missing; missing usage does not mean free |
| `settings` | Thinking mode, output cap, image detail and automatic retries for the request |

Exit codes: `0` means the script completed, `1` indicates a caught API/response error, and `2` indicates invalid arguments, input or configuration.
**The current baseline may only warn and return 0 for empty answers or non-stop responses.**
Do not use the exit code alone to decide whether an answer is valid.
Unified result states, abstention flags and completeness handling in the design are planned work.

## Design invariants

The core scope is: single-page image QA; A/B/C comparison; a fixed validation
subset of original DocVQA; accuracy, corrections/regressions, tool frequency, latency and cost.
Multi-page and cross-document reasoning remain out of scope. A proposed region is candidate evidence,
not proof that the answer has been verified.

The following invariants apply to the strategies and batch execution:
- The QA service assembles and returns the final answer. Logging stores events/results; it does not generate answers.
- Common control logic handles B/C failures; exception branches are omitted from diagram 2. B never transitions into C.
- Before executing a tool, C checks the tool budget and reserves a model call to consume its observation.
- Batch execution checks remaining samples and budget before the first sample, including empty manifests and zero budgets.
- Persist `in_progress` before QA starts. Unresolved states are held for review on recovery, without automatic resending.
- Persisted success, limited and failed results are terminal and skipped on recovery. Retrying a failure requires an explicit new attempt.
- Persistence failures and global authentication failures stop the run; the batch runner handles these exceptions as documented below.

## Module responsibilities and boundaries

[![Core architecture](images/architecture.en.png)](images/architecture.en.png)

Diagram 1 groups entry points, strategy controls and result records; the table below retains the detailed code responsibilities.
Common recording logic collects each model/tool trace. The QA service assembles the final answer and returns it to the caller.

| Module | Responsibility | Input → output |
| --- | --- | --- |
| CLI / demo | Accept image and question; display result | User input → QAInput; QAResult → display |
| Batch runner | Fixed-manifest scheduling, budgets, recovery and persistence | Manifest/configuration → per-sample records |
| QAService | Validate inputs, select strategy, assemble result | QAInput + configuration → QAResult |
| A / B / C strategies | Decide how to answer and when to inspect | Current state → model/tool request or termination |
| Call controls | Validate arguments, enforce budgets, reject repeats, record calls | Action → permission or explicit rejection |
| Model adapter | Encode requests, invoke provider, parse responses and usage | Image/question/observations → response |
| Image and OCR tools | Crop, resize, extract text and coordinates | Image and valid region → observation |
| Records and storage | Events, results and atomic persistence | Structured records → local files |
| Offline evaluator | Join references by ID, score and report | Predictions + references → report |

Only the evaluator may read reference answers. The data adapter must separate raw annotated records
into `QAInput` and an independent `ReferenceRecord`; never pass the original annotated record to a strategy or tool.
The QA service may receive sample IDs for tracing, but not reference answers.

## Three answering strategies

[![Three answering strategies: main flows](images/workflow.en.png)](images/workflow.en.png)

- **A — single pass:** Whole-page image and question → one model request → short answer.
- **B — fixed inspection:** Obtain an initial whole-page answer, call the model to locate a region,
  crop once, then re-answer. The normal path has three model calls and one image-tool call;
  localization is included in cost. Invalid regions, insufficient budget or failures retain the last
  valid answer with an explicit limited status.
- **C — adaptive tool use:** After the initial answer, the model chooses `finish`, `crop` or `ocr`.
  Validate the action, execute the tool, append the observation and return to model decision.
  Every decision call counts. A candidate replaces the last valid answer only after structural
  and completeness validation.

### Controls and exceptions omitted from the diagram

Validate input and configuration before the first request, and validate tool types, arguments and regions before execution.
Invalid input does not trigger a request. Common handling records call latency, usage and status, then returns the answer,
candidate evidence and execution state; these shared steps are not repeated in the diagram.

An initial configurable cap for C is **4 model calls per question, including the initial answer and decisions,
and 2 tool calls**. This is a starting point, not a demonstrated optimum.
At least one model call must remain before executing a tool.
Repeated actions with equivalent normalized regions/arguments, unknown actions, invalid coordinates
and exhausted budgets terminate explicitly. B needs three model calls on its normal path;
a constrained run must not be reported as a completed fixed inspection.

Automatic model retries are disabled by default. A timeout or interrupted process does not establish
that the provider neither processed nor billed the request. Empty, truncated or malformed responses are failures.
`UNKNOWN` is an explicit inability to answer and is tracked separately.
If a later step fails, return the last valid answer with the termination reason; do not present it as fully completed.
Tools may only inspect the current document. Treat document text as data, not executable instructions.

## Batch execution, recovery and evaluation

[![Batch experiments and offline evaluation: main flow](images/experiments.en.png)](images/experiments.en.png)

Diagram 3 shows only preparation, execution, aggregation, scoring and reporting. The runner encapsulates the per-sample loop,
budget checks, recovery decisions and exception handling. Reference answers enter only offline scoring through the dashed arrow;
they are never passed to QA strategies or tools.

### Execution and recovery details

1. Develop prompts, action rules and budgets on the training split. Freeze the validation manifest,
   model settings, prompts and code revision.
2. Use the same manifest, questions, initial prompt and model settings for A/B/C; do not tune against validation references.
   Initially execute each strategy independently and count all its calls. Do not silently reuse initial answers while omitting their cost.
3. Recovery keys include at least `run_id / strategy / sample_id / input_hash / config_hash`.
   Also verify manifest, prompt and code versions. Restore cumulative usage and budget; never reset them to zero.
4. Persist the in-progress state before external requests, with pre-request and post-response records for every call.
   Write results through temporary files and atomic replacement. Stop issuing requests if persistence fails.
   This prevents automatic duplicate sending, but cannot guarantee exactly-once execution by an external API.
5. Skip all persisted terminal states on recovery. In-progress, unknown-outcome and incomplete records become needs-review.
   A new attempt requires explicit operator action; retain the original attempt and its usage.
6. Aggregate every planned sample. Mark unexecuted samples as `not_run`; budget exhaustion must still permit offline aggregation.
7. Join references by sample ID rather than file order; handle multiple references according to the evaluation protocol.

Use the entire fixed manifest as the denominator in the main results table. Missing/invalid answers score zero.
Limited runs with a retained valid answer are scored on that final answer and reported separately by status.
Also report execution completion, valid-answer coverage, abstentions, failures, needs-review and not-run counts.
Avoid reporting accuracy only on successful executions.
I02 freezes separate ANLS/EM policies and checks public reference rules and handcrafted examples; see [scoring details](../data/README.md). Official-server parity has not been tested.

Define correction rate as the fraction of initially wrong answers that become correct, and regression rate as
the fraction of initially correct answers that become wrong. Initially use the frozen EM rule for correctness.
Report numerators, denominators and the count without a valid initial answer; a zero denominator is not applicable.
Report paired A-versus-B/C comparisons, and each B/C run's own initial-to-final changes.
Do not treat initial answers generated in different runs as the same response. Improvement is a hypothesis to test.

Record per-question and per-call latency, usage and state.
Measure per-question end-to-end time from local input processing; store request latency separately and distinguish
these timings from the existing baseline's measurement.
Estimate monetary costs only when model, price version, currency and usage are known.
Report a known subtotal plus unknown items rather than assigning zero cost to missing usage or unknown requests.
A token cap is not a guaranteed monetary cap.
Include call counts, tool frequency, latency distributions and actual cumulative usage, including calls before recovery.

## Current repository layout

This tree lists current source, examples and documentation, excluding Git internals and machine-local environments.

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

- `baseline.py`: compatibility entry delegating to `doclens.cli.main()`; `image_input()` remains importable.
- `src/doclens/`: input, configuration, service, model adapter and result types; no speculative batch/tool strategy stubs.
- `tests/`: offline baseline unit/regression tests using temporary images and mock responses.
- `docs/ITERATIONS.md`: changes, checks, limitations and next steps for each iteration.
- `pyproject.toml` / `uv.lock`: dependency declarations and exact versions. Update the lockfile through uv rather than editing it manually.
- `examples/`: synthetic image and historical connection-test output for onboarding, not a DocVQA dataset.
- `docs/design/`: bilingual guides, target design, editable diagrams and preview images.
- `.env`, `.venv/`, `.idea/`: machine-local configuration, environment and IDE settings, excluded from the committable tree above.

`configs/`, `prompts/`, `manifests/`, `app/` do not exist yet; `runs/` holds ignored local experiment outputs; `tests/fixtures/` now contains synthetic records.
The reusable call sequence is `prepare_input(QAInput(...))` → `load_config()` → `answer_question(prepared, config)`.
Preparation is local; the final step makes one billable request and returns `QAResult` without printing or persisting it.
Default `.env` discovery targets a source checkout with an editable install; other callers can supply `load_config(env_path=...)`.
Automatic configuration discovery after a standalone wheel installation is outside this iteration.

I04 uses an independent inspection-v1 state with per-call/tool traces and retained complete answers. crop.Region uses normalized 0–1 coordinates; traces also store the original-image pixel_box. See the [I04 contract](../experiments/FIXED-INSPECTION.md).

## Planned files and interfaces

Paths below are repository-relative. Implemented portions are marked explicitly; everything else is **planned** and should be added incrementally.

| Path | Responsibility / principal interface |
| --- | --- |
| `baseline.py` | Existing reference entry point: `image_input()`, `main()` |
| `src/doclens/types.py` | Baseline QAInput, PreparedInput, QAResult implemented; Action, Observation, TraceEvent planned |
| `src/doclens/config.py` | ModelConfig construction validation and `load_config()` implemented; experiment validation and `config_hash()` planned |
| `src/doclens/cli.py` | Single-question `main(argv=None)` implemented; batch/scoring use separate runner / evaluation module entries |
| `src/doclens/service.py` | `prepare_input(QAInput)` and `answer_question(PreparedInput, ModelConfig)` returning QAResult implemented |
| `src/doclens/models/client.py` | `generate()`, `locate_region()`, `reread_region()` and `ModelRequestError` implemented, preserving A behavior |
| `src/doclens/control.py` | `authorize_call()`, `record_usage()`, `validate_action()` |
| `src/doclens/strategies/single_pass.py` | `run()`; strategy A |
| `src/doclens/inspection.py` | B `run_batch()`, `load_state()`, `summarize()` and run/score CLI implemented; no separate strategies/fixed_inspection.py yet |
| `src/doclens/strategies/adaptive.py` | `run()`; bounded strategy C loop |
| `src/doclens/tools/image.py` | `image_input()` validation and original-byte encoding implemented |
| `src/doclens/tools/crop.py` | Region, legacy `parse_region()`, v2 `parse_localization()`, `crop_region()` implemented; normalized boxes, pixel mapping, margins and bounded resize |
| `src/doclens/tools/ocr.py` | `extract_text()`; optional OCR backend |
| `src/doclens/data/docvqa.py` | QASample, ReferenceRecord, `load_inputs()`, `load_references()` implemented; frozen manifests implemented in data/manifest.py |
| `src/doclens/data/manifest.py` | `freeze_manifest()`, `load_manifest()`, `preflight()` implemented; frozen IDs/order and image hashes |
| `src/doclens/runner.py` | `run_batch(resume=...)`, `score_run()`, `load_state()` and freeze/run/score commands implemented |
| `src/doclens/storage.py` | Atomic JSON, checksum envelopes and OS lock implemented; events saved inside state snapshots |
| `src/doclens/evaluation/metrics.py` | `levenshtein()`, `anls()`, `exact_match()` implemented; I04 revision rates implemented in evaluation/inspection.py |
| `src/doclens/evaluation/report.py` | Prediction, `from_baseline()`, `load_predictions()`, `evaluate_run()` implemented |
| `src/doclens/evaluation/inspection.py` | B `score_run()`, `transitions()` implemented; full-manifest scoring, execution status, within-B revisions and A/B pairing |
| `src/doclens/evaluation/__main__.py` | Offline `python -m doclens.evaluation` command implemented |
| `app/demo.py` | Demo of image, question, answer, candidate regions and trace |
| `configs/`, `prompts/`, `manifests/` | Tracked configuration, versioned prompts and sample ID manifests |
| `tests/unit/`, `tests/regression/`, `tests/fixtures/` | Baseline/data/scoring tests and synthetic annotation/prediction fixtures implemented |
| `runs/<run_id>/` | Local configurations, per-sample results, events and reports; excluded from Git |

## Data structures

The baseline currently implements `QAInput(image_path, question)`, `PreparedInput(question, image_url, size)`
and `QAResult(requested_model, returned_model, answer, finish_reason, latency_seconds, usage, settings)`, matching historical JSON.
`ModelConfig` contains connection settings; its API key is excluded from default repr. Do not serialize the entire config into logs.
I02 also adds QASample, ReferenceRecord and Prediction; see [data interfaces](../data/README.md).
The table below describes **target structures**. Existing types will be expanded or migrated during evaluation work; this is not the current API inventory.

| Structure | Key fields and constraints |
| --- | --- |
| QAInput | sample_id, image_path, image_hash, question, dimensions; **no answers field** |
| ReferenceRecord | sample_id, answers; evaluation only |
| RunConfig | schema_version, strategy, provider, model, prompt hash, budgets, manifest hash, code_revision; no secrets |
| Action | type=finish/crop/ocr; image_id, bbox or answer; strict schema validation |
| Region | Original-image coordinates `[x1,y1,x2,y2)`, inclusive top-left and exclusive bottom-right; within image bounds and positive area |
| Observation | tool, source_image_id, original-image region, scale transform, text/image reference, error state |
| TraceEvent | sample_id, attempt_id, call_id, phase, time, latency, requested/returned model, usage or null, error code |
| QAResult | initial_answer, final_answer, status, stop_reason, candidate regions, trace_refs, cumulative calls/usage; answers may be null |
| SampleState | not_run → in_progress → completed / limited / failed / needs_review; recovery converts unresolved in_progress to needs_review |
| RunManifest | run_id, sample order, input hashes, configuration/code/prompt hashes, cumulative budget ledger |

Execution `status` does not imply answer correctness; only offline scoring determines correctness.
Track `UNKNOWN` as abstention, not as evidence supporting an answer.
Nested crop/OCR coordinates must map back to the original image. Upscaling does not create missing textual detail.
Record image hashes and references; do not log Base64 request bodies or secrets by default.

## Risks and test design

| Risk | Control and necessary tests |
| --- | --- |
| Reference leakage | QAInput allowlist; verify that service/tools never receive answers; mocked regression predictions remain unchanged when references are removed |
| Misreading / incorrect regions | Preserve coordinates/transforms; test boundaries, empty/out-of-range regions, nested crops and inverse scale mappings |
| Repeated calls / budget overrun | Mock models/tools; test zero budget, last decision call, reserved follow-up call, repeated and unknown actions |
| Incomplete responses / later failures | Test empty, truncated, malformed and UNKNOWN responses; retain only the last valid answer with the right reason |
| Duplicate billing after interruption | Inject interruption before request, after response and before result persistence; verify no unknown attempt is resent and no budget is reset |
| Inconsistent recovery / disk failure | Test changed config/image/manifest, terminal-state skipping, atomic-write failure and stopped scheduling |
| Incorrect metric or denominator | Handcrafted multiple references, empty predictions, zero denominators, missing results and ANLS threshold boundaries |
| Model drift / nondeterminism / sampling bias | Freeze manifest/configuration and record requested/returned models and date; document limitations rather than claim determinism |
| Document instructions, unsafe paths or sensitive data | Data-only document handling, tool allowlist, path/size limits; test malicious actions and redacted logging |
| OCR availability / performance differences | Pin backend/version; test unavailable tool; report local OCR time separately from cloud inference cost |

Offline regression uses small synthetic images and fixed mock responses, checking states, call counts, action order,
coordinates and output fields. Preserve the current `--dry-run` and synthetic connection example when refactoring.
Online regression is manually triggered on a small, budget-limited development set; it does not require exact
model wording or repeatedly tune against the held-out validation set.
Run the validation experiment after freezing the design.
### Available offline checks

Run from the repository root:

```bash
uv run --locked python -m unittest discover -s tests -v
```

All 99 current offline tests pass. The original 22 I01 tests cover image content/corruption/dimensions/size, question validation, configuration precedence,
endpoint restrictions, dry-run without configuration or requests, and full-path request parameters, call counts, JSON, errors and warnings.
Both entry points are also checked using dry-run from another working directory. Tests use temporary config and mocks;
they do not read the real `.env` or incur model charges. I02 adds 21 data/scoring tests. I03 adds 20 batch/recovery tests. I04 adds 36 crop/tool, per-call recovery, compatibility and paired-scoring tests. Real smoke and 50-question B runs were verified; the latter had 11 invalid localizations and no net score gain. See the B results for strict-score versus answer-content differences.

After installation, this optional short entry point has the same behavior:

```bash
uv run --locked doclens --image examples/sample_document.png --question "What is the meeting date?" --dry-run
```

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Clone fails with `Repository not found` or `Permission denied (publickey)` | Check private-repository access and the GitHub account associated with the SSH key; Git authentication is separate from the DeepSeek key |
| `uv: command not found` | Install uv as described above, open a new terminal and check `uv --version` |
| Missing `openai`, `dotenv` or `PIL` | Run `uv sync --locked` at the repository root and launch through `uv run --locked`; use `.venv/bin/python` in PyCharm |
| `--locked` reports an inconsistent lockfile | Check for missing dependency changes from the repository; if the change is intentional, update through uv and review configuration and lockfile together |
| Image not found or format/size/dimension error | Paths are relative to the current working directory, or may be absolute; verify actual JPEG/PNG/WebP content and the 20 MiB / 8192-pixel limits |
| `Set DEEPSEEK_API_KEY...` | Edit the repository-root `.env` and enter a nonempty key; the template is intentionally blank and dry-run needs no key |
| Editing `.env` has no effect | Check same-named system/PyCharm environment variables, which take precedence |
| Official endpoint validation fails | Only the official DeepSeek address and its `/v1` form are allowed; setting a Bailian address does not implement a provider switch |
| API returns an HTTP error | Use the reported status code to check the account, model permissions, balance and service status; the script does not retry automatically |
| Timeout or connection failure | Check networking and provider usage first; processing may already have happened and an unknown outcome does not mean zero billing |
| Empty `answer` or non-`stop` response with exit code 0 | The current script may only warn; inspect JSON and stderr rather than relying solely on the exit code |
| `UNKNOWN` or a wrong answer | This is a model result, not necessarily a crash; inspect the image and question. Automatic re-reading is not implemented and correctness is not guaranteed |
| No result files | The original single-question entry prints only; batch execution saves state.json and score generates prediction/report files; see the experiment guide |
| No OCR backend, adaptive loop or demo | Install Tesseract for optional OCR; adaptive C and the demo remain planned |

## Team and collaboration

The team members are **Qiyao Shen** (GitHub: `qiyaoshen`) and **Yuyang Dong**.
Qiyao is doing the initial development. Assign future module ownership through Issues rather than assuming teammate assignments.

Suggested daily workflow:

1. Record the task, owner and acceptance criteria in [GitHub Issues](https://github.com/qiyaoshen/doclens/issues).
2. Check the working tree, update local `main`, and create a task branch such as `feat/docvqa-loader`, `fix/image-validation` or `docs/quick-start`.
3. Before the first commit, confirm Git name/email and GitHub authentication. PyCharm may be used for branches, commits, pushes and pulls.
4. Run appropriate local checks; developers explicitly trigger billable connection tests manually. Review the diff and include only task-related files.
5. Push the task branch and open a PR explaining the change, validation and limitations. During team development,
   the other member reviews before merging; during initial solo development, record self-checks in the PR.
6. After merging, update local `main`. Keep both language guides synchronized and update PNGs alongside draw.io edits.

When reporting a problem, include reproduction steps, command, Python version, model name, error code and sanitized logs.
Do not attach `.env`, API keys or complete request bodies. Prefer synthetic images when they reproduce the issue.
Update the [iteration and handoff notes](../ITERATIONS.md) with scope, validation, limitations and next steps for each iteration; Git is authoritative for commit/PR status.
The offline baseline suite exists; add relevant tests for new features rather than substituting dry-run for the test command.

## Implementation sequence and deliverables

1. **I01 implemented:** Refactor the baseline into reusable modules while preserving A's behavior/settings and add offline regression tests.
2. **I02 implemented:** reference isolation and offline scoring. **I03 implemented:** frozen manifests, sequential batches, recovery and call caps. Global token/money caps remain planned.
3. **I04 implemented locally:** fixed inspection B and paired scoring; real smoke and 50-question comparison verified; improve localization protocol reliability and assess evidence coverage before scaling.
4. Evaluate B's OCR-selection variant, then implement C's bounded tool loop and measure its contribution.
5. Complete region/trace visualization, frozen experiments and the course report.

Final deliverables: runnable code and locked environment; data acquisition/version instructions;
configuration, prompts and manifests; sanitized execution records and experiment reports;
unit/regression tests; demo; course report; and bilingual design documentation with editable diagrams.
Do not commit raw datasets, model weights, secrets or complete generated run outputs.

## Maintaining these documents

Both languages share page node IDs and connectivity; only labels are localized.
Synchronize both versions and their explanations after workflow changes, and keep implementation status explicit.
Keep current functionality, configuration and examples synchronized with code; update feature status only after implementation. Historical connection output is reference material, not a new benchmark result.

I04.1 adds the explicit normalized_1000 localization protocol and 8 offline tests (107 total). The real 15-question diagnostic is verified: all coordinates/crops valid, but complete target evidence in only 3 crops by qualitative review; initial→final EM 11/15→10/15. Historical B50 results use v1. See [protocol and commands](../experiments/LOCALIZATION-V2.md).

I04.2 revises only the evidence-localization prompt; 107 offline tests pass. The same 15-question diagnostic is verified: EM 11/15→12/15 with one correction, and complete crop evidence 3→8/15 by qualitative review; see [execution plan](../experiments/LOCALIZATION-V2.md).
