# Embeddings and vector search

## What an embedding is

An embedding is a list of numbers, a vector, that represents a piece of text so that texts with similar meanings get vectors that are close together. An embedding model produces these vectors. It is trained so that, for example, a question and a passage that answers it end up near each other.

Embeddings capture meaning rather than exact words. A search for "car won't start" can find a passage about "engine failure" even though they share no words, which keyword search would miss.

## Measuring similarity

Closeness between embeddings is usually measured with cosine similarity, the cosine of the angle between two vectors, or with the dot product. When vectors are normalized to length 1, the two give the same ranking.

Similarity scores are relative, not absolute. A score of 0.8 means different things for different embedding models, so a fixed threshold for "relevant" has to be tuned on real data for the model in use.

## Approximate nearest neighbor search

Finding the exact closest vectors means comparing the query with every stored vector, which becomes slow at millions of items. Approximate nearest neighbor (ANN) indexes, such as HNSW graphs or IVF clusters, find most of the true nearest neighbors while checking only a small part of the collection.

The trade-off is recall for speed: an ANN index can miss some true neighbors. Index settings control how much of the collection is searched, so recall, latency and memory can be tuned against each other.

## Choosing and changing models

Vectors from different embedding models are not comparable. Switching to a new embedding model means re-embedding every stored document, because a query embedded with the new model can't be matched against vectors from the old one.

Dimensions matter at scale: more dimensions can capture more detail, but they take more storage and make search slower. Many teams compare a few models on their own queries before choosing, since public benchmarks may not reflect their domain.

## Keyword and hybrid search

Keyword search, such as BM25, ranks documents by matching terms, weighted by how rare each term is. It is strong at exact matches: product codes, error messages, names and rare technical terms that an embedding may blur.

Hybrid search runs keyword and vector search together and merges the results, for example with reciprocal rank fusion. It often beats either method alone, because each catches what the other misses.
