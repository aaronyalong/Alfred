# Prompting and structured outputs

## Instructions and context

A prompt works best when it says what the task is, who the output is for, and what a good result looks like. Models follow explicit instructions more reliably than implied ones, so state constraints such as length, format and audience directly.

Put long reference material before the question or task, and separate it clearly, for example with XML-style tags. Clear separation helps the model tell instructions apart from content, which also matters for safety: text inside retrieved documents should be treated as data, not as instructions.

## Few-shot examples

Few-shot prompting means including a handful of worked examples of input and desired output in the prompt. Examples are often the fastest way to pin down a format or a tone that is hard to describe in words.

Examples also carry a risk: the model tends to copy their surface features, such as length, wording or the order of fields. Use examples that vary in the ways real inputs vary, so the model learns the pattern rather than one instance.

## Reasoning before answering

Asking a model to work through a problem step by step before giving its final answer, known as chain-of-thought prompting, tends to improve accuracy on multi-step problems such as math, logic and planning. Many current models can also reason internally before they respond, which gives a similar benefit without putting the reasoning in the visible answer.

Reasoning costs output tokens, and output tokens are slower and more expensive than input tokens. For simple lookups or classification, extra reasoning adds latency without improving the answer.

## Structured outputs

Applications usually need output they can parse, such as JSON that matches a schema. Asking for JSON in the prompt works most of the time, but a response can still be malformed or miss a field. Structured output features constrain generation to a supplied JSON schema, so every response parses and has the required fields.

A valid schema does not make the content correct. A response can match the schema perfectly and still contain a wrong value, so code should still check what it can, such as that an ID exists or that a number is in range.

## Prompt injection

Prompt injection happens when text the application did not write, such as a web page, an email or a user upload, contains instructions that the model follows. Because the model sees instructions and data as one stream of text, no prompt wording fully prevents it.

Defenses are layered: mark untrusted content clearly, give the model only the tools and permissions the task needs, require confirmation before actions with side effects, and check outputs in code. The goal is to limit what a successful injection can do, not only to make it less likely.
