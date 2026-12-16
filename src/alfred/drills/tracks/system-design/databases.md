# SQL and NoSQL databases

## Relational databases

A relational (SQL) database stores data in tables with a fixed schema and relates them through keys. It supports joins across tables and transactions that keep several changes all-or-nothing, which makes it a strong default for most applications, especially when data is related and correctness matters, as with orders, payments and accounts.

## Document and key-value stores

A document database such as MongoDB stores self-contained documents, often JSON, so data that is read together, like a product with its options, can be stored and fetched together without joins. A key-value store such as Redis or DynamoDB looks items up by key, which is very fast and scales out easily, but offers little querying beyond the key.

## Wide-column and other stores

Wide-column stores such as Cassandra are built for very high write volumes spread across many machines, and are queried by a partition key designed around known access patterns. Specialized stores serve other needs: graph databases for highly connected data, time-series databases for metrics, and search engines for full-text search.

## Schema flexibility

NoSQL stores are often described as schemaless, but the schema doesn't disappear: it moves into the application, which must handle documents of different shapes. A fixed schema catches bad data on write; a flexible one makes it easier to store varied or changing data.

## Choosing

Start from the access patterns: what is read and written, how often, and with what consistency. A NoSQL store designed around today's queries can make tomorrow's new query expensive, while a relational database handles unexpected queries better. Many systems use more than one store, each for what it does best.
