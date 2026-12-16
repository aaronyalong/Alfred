# Sharding

## Why shard

Sharding, also called partitioning, splits a dataset across several machines, each holding part of the data. Replication copies the same data; sharding divides it. Sharding is needed when the data or the write load is too big for one machine, since adding read replicas doesn't help with writes.

Each shard is usually replicated as well, so sharding and replication are used together.

## Choosing a shard key

The shard key decides which shard a row lives on, such as a user ID or a tenant ID. A good key spreads data and traffic evenly and keeps the data most queries need on one shard.

A poor key creates hot spots: one shard gets far more traffic than the rest. Sharding by date, for example, sends every new write to the shard holding today, while the others sit idle.

## Range and hash partitioning

Range partitioning gives each shard a continuous range of keys, such as names from A to F. Range queries are efficient because neighboring keys sit together, but uneven key distributions create hot spots.

Hash partitioning applies a hash function to the key and assigns shards by hash. It spreads keys evenly, but neighboring keys end up on different shards, so a range query has to ask every shard.

## Queries across shards

A query that includes the shard key goes to one shard. A query that doesn't, such as finding users by email when the data is sharded by user ID, has to be sent to every shard and the results merged, which is slower and gets worse as shards are added.

Common fixes are a secondary index that maps the other field to the shard key, or keeping data that is read together on the same shard. Transactions and joins across shards are hard, so designs try to avoid them.

## Rebalancing

As data grows, shards must be split or moved to new machines. Assigning keys by hash modulo the number of machines is a trap: changing the number of machines changes the home of almost every key.

Instead, systems create many more partitions than machines and move whole partitions when machines are added, or use consistent hashing, so only a small share of the data has to move.
