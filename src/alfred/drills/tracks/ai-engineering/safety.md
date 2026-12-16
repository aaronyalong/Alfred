# Safety and guardrails

## Risks in production

An LLM application can fail in ways ordinary software doesn't: it can state false things confidently, follow instructions hidden in content it reads, reveal data it was given, or produce harmful or off-brand text. Guardrails are the checks around the model that limit these failures.

## Input and output checks

Input checks look at what comes in before the model sees it, for example blocking requests far outside the product's purpose or flagging possible prompt injection. Output checks look at what the model produced before anyone sees it or before it is acted on: validating structure, checking claims against sources, or screening for content that shouldn't be shown.

Checks can be code, such as a schema or a regular expression, or a separate model call acting as a classifier. Code is cheap and predictable; a classifier catches what rules can't, at the cost of latency and its own errors.

## Least privilege

A model should get only the data and tools its task needs. If a support bot can only read the current customer's orders, an injected instruction can't make it reveal another customer's data, however it is phrased.

Credentials should stay in the application, never in the prompt, and tool calls should run with the user's permissions, not with broad service-level access.

## Humans in the loop

For actions that are costly or hard to undo, such as payments, sending messages or deleting data, a person should confirm before the action runs. The confirmation should show what will actually happen, not just the model's summary of it.

## Monitoring

Guardrails need monitoring. Logging inputs, outputs and tool calls, with care for personal data, makes it possible to find failures, measure how often checks trigger, and add new failure cases to the eval set. Collect user reports of bad answers and review them regularly.
