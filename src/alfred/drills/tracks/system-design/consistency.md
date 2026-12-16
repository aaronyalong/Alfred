# Consistency and CAP

## Strong and eventual consistency

In a strongly consistent system, once a write succeeds, every later read sees it, as if there were only one copy of the data. The strongest form is called linearizability.

In an eventually consistent system, copies may disagree for a while after a write, but they converge if no new writes arrive. Reads can return old values in the meantime. Eventual consistency allows faster writes and better availability, at the cost of anomalies the application must tolerate.

## The CAP theorem

The CAP theorem says that when a network partition splits a distributed system, the system must choose between consistency and availability: either refuse some requests until the partition heals, or keep answering and risk returning stale or conflicting data.

Partitions can't be ruled out in a real network, so the practical choice is what to give up during one. CAP says nothing about normal operation, when a system can have both.

## Latency and PACELC

PACELC extends CAP: if there is a partition, choose between availability and consistency; else, even when the network is fine, choose between latency and consistency. Keeping copies strongly consistent means waiting for other nodes on writes or reads, which costs time.

This is why many systems let each request choose its consistency level, so a request that needs fresh data pays for it and others don't.

## Quorums

In a leaderless system with N copies of each item, a write waits for W of them to confirm, and a read asks R of them. If W + R is greater than N, every read overlaps at least one copy that has the latest write.

With N = 3, choosing W = 2 and R = 2 is common: it tolerates one slow or failed copy on both reads and writes.

## Choosing per feature

Different data needs different guarantees. An account balance, an inventory count or a unique username needs strong consistency, because acting on a stale value causes real errors. A like count, a view counter or a list of recommendations can usually be eventually consistent.
