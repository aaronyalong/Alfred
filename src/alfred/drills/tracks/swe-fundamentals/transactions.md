# Transactions and isolation

## ACID

A database transaction groups operations so they behave as one. ACID names its guarantees: atomicity, where all of a transaction's changes happen or none do; consistency, where a transaction moves the database from one valid state to another, respecting its constraints; isolation, where concurrent transactions don't see each other's partial work; and durability, where committed changes survive a crash.

## Anomalies

Weak isolation allows anomalies. A dirty read sees another transaction's uncommitted changes. A non-repeatable read gets different values when reading the same row twice in one transaction, because another transaction changed it in between. A phantom read sees new rows appear when re-running the same query. A lost update happens when two transactions read a value, both change it and the second write overwrites the first.

## Isolation levels

SQL defines levels that trade safety for concurrency. Read committed, the default in PostgreSQL, prevents dirty reads. Repeatable read also prevents non-repeatable reads. Serializable, the strongest, makes concurrent transactions behave as if they ran one after another, at the cost of more waiting or more transactions aborted and retried.

## Optimistic and pessimistic locking

Pessimistic locking takes a lock before changing data, such as SELECT ... FOR UPDATE, so others wait. Optimistic locking doesn't lock: each row carries a version number, and an update succeeds only if the version is unchanged since it was read; otherwise the application retries. Optimistic suits data that rarely conflicts; pessimistic suits data that conflicts often.

## Transactions across services

A transaction works within one database. When an operation spans several services, each with its own database, a common pattern is a saga: a sequence of local transactions, where each failure triggers compensating actions that undo the earlier steps, such as refunding a payment when shipping fails.
