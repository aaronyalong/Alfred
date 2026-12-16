# Inference cost and latency

## What drives cost

API pricing is per token, with output tokens usually costing several times as much as input tokens. The cost of a request is roughly its input tokens times the input price plus its output tokens times the output price, so long prompts sent on every request and long answers both add up.

Model choice is the biggest lever: smaller models can cost a small fraction of the largest ones and are often good enough for simple tasks such as classification or extraction.

## What drives latency

Latency has two parts: the time to the first token, which grows with the length of the input, and the time to generate the output, which grows with the number of output tokens. Output is produced one token at a time, so a long answer is slow even on a fast model.

Streaming sends tokens to the user as they are generated. It doesn't make the full answer faster, but the user sees the response start almost at once.

## Prompt caching

Many requests share a long, unchanging prefix, such as a system prompt, tool definitions or a document. Prompt caching stores the model's processing of that prefix, so later requests that start with the same text are cheaper and start faster.

Caching works on exact prefixes: anything that changes, such as a timestamp near the start of the prompt, breaks the cache for everything after it. Put stable content first and variable content last.

## Batching

Work that doesn't need an answer right away, such as labeling a dataset overnight, can be sent as a batch. Batch APIs process requests asynchronously, usually within hours, at a lower price than individual requests.

## Routing and other levers

Routing sends each request to the cheapest model that handles it well, for example a small model for easy requests and a large one for hard ones. Shorter outputs, from asking for concise answers or setting a limit on output tokens, cut both cost and latency.

Measure cost per completed task, not per request: a cheap model that needs several tries to get a task right can cost more than a better model that gets it right once.
