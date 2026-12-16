# Replication

## Why replicate

Replication keeps copies of the same data on several machines. It protects against losing data when a machine fails, keeps the service available during failures, and can spread read traffic across the copies. Copies can also be placed near users in different regions to cut latency.

## Leader and followers

In single-leader replication, one node, the leader, accepts all writes and sends each change to the followers. Reads can go to any copy. This is simple and avoids conflicting writes, but the leader is a bottleneck for writes and a single point of failure until a new leader is chosen.

Multi-leader and leaderless designs accept writes on several nodes, which helps availability and writes across regions, at the cost of having to resolve conflicting writes to the same data.

## Synchronous and asynchronous replication

With synchronous replication, the leader waits until a follower confirms a write before reporting success. A confirmed write is then on two machines, but every write is slower, and a slow or down follower can stall writes.

With asynchronous replication, the leader reports success without waiting. Writes are fast, but if the leader fails, writes that hadn't reached a follower yet can be lost. Many systems use a mix: one synchronous follower and the rest asynchronous.

## Replication lag

Asynchronous followers trail the leader by some amount, called replication lag: usually milliseconds, but seconds or more under load. A read from a follower can therefore return old data.

One visible symptom: a user saves a change and reloads the page, and the read goes to a follower that doesn't have it yet, so the change seems to vanish. Read-your-writes consistency fixes this, for example by reading a user's own recent changes from the leader.

## Failover

When the leader fails, a follower is promoted to be the new leader, either automatically or by an operator. Automatic failover is faster, but it risks split brain: if the old leader was only cut off rather than down, two nodes may both accept writes.

Systems guard against this with a majority vote among the nodes, so only one side of a network split can elect a leader, and by fencing the old leader off so its writes are refused.
