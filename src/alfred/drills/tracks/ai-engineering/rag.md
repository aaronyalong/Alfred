# Retrieval-augmented generation

## Why retrieval

Retrieval-augmented generation (RAG) answers a question by first retrieving relevant passages from a collection, then giving them to the model along with the question. The model answers from text it was shown, instead of relying only on what it learned in training.

This brings three benefits: answers can use private or recent information the model never saw, they can cite their sources, and the collection can be updated without retraining. When the whole collection fits comfortably in the model's context window, it can be simpler to skip retrieval and include everything.

## Chunking

Documents are split into chunks before they are embedded, because retrieval returns passages, not whole files. Chunk size is a trade-off: small chunks match a query precisely but can lose the surrounding context, while large chunks keep context but dilute the match and use more of the prompt.

Splitting along the document's own structure, such as headings, paragraphs or slides, usually works better than cutting every fixed number of characters, which can split a sentence or a table in half. Overlap between neighboring chunks, and a chunk's heading stored with it, help keep meaning that would otherwise be cut off.

## Retrieval and reranking

A common pipeline first retrieves a generous set of candidates quickly, for example the top 50 by vector or hybrid search, then reranks them with a slower, more accurate model and keeps only the best few for the prompt. A reranker, often a cross-encoder, reads the query and each passage together, so it judges relevance better than comparing two separately computed embeddings.

Retrieval quality limits answer quality: if the right passage is not retrieved, the model cannot use it. Measuring retrieval on its own, for example with recall at k, shows whether a wrong answer came from retrieval or from generation.

## Grounding and citations

Instructing the model to answer only from the provided passages, and to cite them, makes answers checkable. It should also be told what to do when the passages don't contain the answer: usually to say so rather than guess.

A citation is only useful if it is right. Code can verify part of it cheaply, for example that a quoted span really appears in the cited passage, which catches a model citing a passage that does not support its claim.

## Common failures

Most RAG failures fall into a few groups: the answer was not in the collection, it was there but not retrieved, it was retrieved but ranked too low to be included, or it was included but the model ignored or misread it. Each needs a different fix, which is why each stage should be measured separately.

Questions about the whole collection, such as how many contracts mention a penalty clause, are hard for RAG, because they need every relevant passage, not the top few. They usually need a different approach, such as a query over structured data extracted ahead of time.
