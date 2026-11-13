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

Initial setup. Implementation and experiments are in progress;
no experimental results are available yet.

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

Python is the planned implementation language.
Environment setup and run instructions will be added with the first
working implementation.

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
