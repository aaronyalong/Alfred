# Evaluating LLM applications

## Why evals

An eval is a set of test inputs with a way to score the outputs, run every time the prompt, model or pipeline changes. Without one, a change that fixes the example you were looking at can quietly break ten others.

Good evals come from real use: actual user questions, past failures and the hard cases you already know about. A few dozen well-chosen examples that reflect real traffic are more useful than thousands of synthetic ones that do not.

## Code-based checks

Whenever an output can be checked by code, check it with code: whether JSON parses, whether a required field is present, whether a quote appears in the source, whether an answer matches a known value. Code checks are fast, free to run and give the same result every time.

They work best for format and verifiable facts. They cannot judge qualities such as whether an explanation is clear or a summary is faithful, which need a person or a model to read the output.

## LLM as a judge

An LLM judge is a model asked to grade outputs, usually against a written rubric. It scales human-like judgment to many outputs, but it has known biases: judges can prefer longer answers, prefer the first of two options shown, or favor outputs from their own model family.

A judge is itself a model to be evaluated. Before trusting its scores, compare them with human labels on the same outputs, for example with Cohen's kappa, which measures agreement beyond what chance would produce. Asking for specific pass or fail criteria tends to give more consistent judgments than a score from 1 to 10.

## Offline and online evaluation

Offline evals run on a fixed dataset before a change ships, so results can be compared between versions. Online evaluation measures real use after release: user feedback, retries, edits to the output, and A/B tests between versions.

The two answer different questions. Offline evals catch regressions early and cheaply; online signals show whether users are actually better off, including on inputs no one thought to test.

## Keeping evals honest

If prompts are tuned again and again against the same examples, they start to fit those examples rather than the task: the same overfitting seen in machine learning. Keeping a held-out set that is not used while tuning shows whether a gain carries over.

Small eval sets give noisy results: on 20 examples, one changed answer moves the score by five points. Report the number of examples with every score, and treat small differences as noise until a larger set confirms them.
