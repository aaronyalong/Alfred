# Agents and tool use

## Tool use

Tool use, also called function calling, lets a model ask the application to run a function. The application describes each tool with a name, a description and a JSON schema for its inputs. The model replies with a tool call, the application runs it and sends the result back, and the model continues.

The model never runs anything itself: the application decides whether and how each call is executed. This is where permissions, validation and logging belong.

Tool descriptions are prompts. A clear description of what a tool does, when to use it and what its inputs mean has a large effect on whether the model calls it correctly.

## The agent loop

An agent is a model that runs in a loop: it decides on an action, calls a tool, reads the result and decides again, until the task is done or a limit is reached. The model chooses the steps, rather than code fixing them in advance.

That flexibility has costs: agents use more tokens, take longer and are harder to test than a fixed pipeline. When the steps of a task are known in advance, a workflow where code calls the model at fixed points is usually cheaper and more reliable.

## Context management

Every tool result is added to the conversation, so long-running agents fill their context window. Ways to manage it include trimming or summarizing old tool results, keeping notes in a file the agent can read back, and handing self-contained subtasks to subagents that return only a summary.

Tool results should be concise. Returning a whole web page or a full database table wastes context and can bury the part the model needed; returning the relevant part, with a way to ask for more, works better.

## Reliability and limits

Small error rates compound over many steps: an agent that gets each step right 95% of the time completes a 20-step task without any error only about a third of the time. Checking results along the way, such as running tests after a code change, catches errors before they build on each other.

Agents need hard limits: a maximum number of steps, a time or cost budget, and a clear way to stop. Errors from tools should be returned to the model as results it can react to, rather than crashing the loop.

## Safety

An agent's tools define what it can do, so give it only the tools and permissions the task needs. Actions that are hard to undo, such as sending messages, spending money or deleting data, should need confirmation from a person.

Anything an agent reads, such as web pages, emails or files, can contain prompt injection. An agent that can both read untrusted content and take consequential actions is the riskiest combination, and limiting either one reduces the risk the most.
