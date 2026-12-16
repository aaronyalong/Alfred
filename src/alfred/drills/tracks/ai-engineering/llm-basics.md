# How LLMs work

## Tokens

LLMs read and write tokens, not characters or words. A token is a piece of text from a fixed vocabulary, often a common word or part of a word; in English a token averages roughly four characters. Prices, context limits and speed are all measured in tokens.

Tokenization explains some odd failures: a model may struggle to count the letters in a word, because it sees the word as one or two tokens rather than as letters.

## Next-token prediction

A language model is trained to predict the next token given the tokens before it. It generates text one token at a time: it computes a probability for every token in its vocabulary, picks one, appends it and repeats.

Pretraining on a large amount of text produces a model that continues text well. Further training, such as instruction tuning and reinforcement learning from human feedback, turns it into an assistant that follows instructions.

## Sampling

Temperature controls how the next token is picked. At temperature 0 the model nearly always takes the most likely token, which makes output close to deterministic; higher temperatures flatten the probabilities and make less likely tokens more common, giving more varied output.

Top-p sampling picks only from the smallest set of tokens whose probabilities add up to p, cutting off the unlikely tail. Low temperature suits extraction and classification; higher temperature suits brainstorming and creative writing.

## The context window

The context window is the maximum number of tokens the model can take in at once, counting the prompt, any documents and the conversation so far, plus the output it generates. Anything outside it is invisible to the model.

A model has no memory between requests: a chat application sends the whole conversation again with each new message. A larger context costs more and can be slower, and models may use information in the middle of a very long context less reliably than information near the start or end.

## Hallucination

A hallucination is a fluent, confident statement that is false or not supported by the given sources. It happens because the model generates plausible text; it isn't looking facts up unless the application gives it sources or tools.

Grounding answers in provided documents, allowing the model to say it doesn't know, and checking claims such as citations in code all reduce hallucinations. None of them removes hallucinations entirely.
