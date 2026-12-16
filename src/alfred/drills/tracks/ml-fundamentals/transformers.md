# Transformers and attention

## Why transformers

Recurrent networks read a sequence one step at a time, which is slow to train and makes it hard to connect distant words. A transformer processes all positions of a sequence at once and lets each position look directly at every other through attention, which parallelizes well on GPUs and handles long-range dependencies.

## Self-attention

Each token's representation is projected into three vectors: a query, a key and a value. A token's query is compared with every token's key, the scores are scaled and turned into weights with softmax, and the token's new representation is the weighted sum of the values. This way each token gathers information from the tokens most relevant to it, such as a pronoun attending to the noun it refers to.

Because every token attends to every other, the cost of attention grows with the square of the sequence length, which is one reason long contexts are expensive.

## Multi-head attention and positions

Multi-head attention runs several attention operations in parallel, each with its own projections, so different heads can track different relationships, such as syntax and meaning. Attention itself ignores order, so transformers add positional information to the tokens, through positional encodings or embeddings, so the model knows where each token is.

## The transformer block

A transformer stacks identical blocks. Each block has an attention layer and a feed-forward network applied to each position, both wrapped with residual connections and layer normalization, which keep deep stacks trainable.

## Encoders and decoders

Encoder models such as BERT let every token attend to the whole input, which suits understanding tasks such as classification and embeddings. Decoder models such as GPT and Claude use causal masking, so each token attends only to earlier ones, which lets them generate text one token at a time. Encoder-decoder models, such as the original transformer for translation, encode an input and decode an output from it.
