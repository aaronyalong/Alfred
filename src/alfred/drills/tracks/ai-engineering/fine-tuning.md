# Fine-tuning versus prompting

## What fine-tuning is

Fine-tuning continues training a pretrained model on a smaller set of examples for a specific task, changing its weights. The result is a model that behaves differently by default, without the instructions or examples having to be in every prompt.

## Try prompting first

Most applications should start with prompting, because it is fast to change, needs no training data and works with the newest models as soon as they are released. Better instructions, a few examples and retrieval solve most problems that look like they need fine-tuning.

Fine-tuning ties the application to one model version: every change of base model means training again.

## When fine-tuning helps

Fine-tuning helps when a behavior is hard to describe but easy to show with many examples, such as a precise output style, a narrow classification task or a domain's way of writing. It can also make a smaller, cheaper and faster model match a larger one on one narrow task, and shorten prompts that would otherwise carry long instructions.

## Knowledge versus behavior

Fine-tuning is better at teaching behavior and format than at adding facts. To give a model knowledge that changes, such as product documentation, retrieval is usually the better tool: it can be updated at once, and answers can cite their sources.

## Data and evaluation

A fine-tune is only as good as its examples: a few hundred clean, consistent examples often do better than thousands of noisy ones, because the model learns the mistakes too. Hold out examples to evaluate on, and compare the fine-tuned model against a well-prompted base model, since that is the alternative it has to beat.

LoRA and other parameter-efficient methods train a small number of extra weights instead of all of them, which makes fine-tuning much cheaper and lets one base model serve several fine-tuned variants.
