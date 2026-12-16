# Caching

## Why cache

A cache keeps copies of data in a faster place, usually memory, so repeated reads don't go back to a slower source such as a database or another service. Caching cuts latency and takes load off the source, which often matters more: a cache can let a database serve many times the traffic it could handle alone.

Caches work because access is uneven: a small share of items gets most of the reads. The hit rate, the share of reads served from the cache, says how well a cache is doing.

## Cache-aside and write strategies

In cache-aside, the most common pattern, the application checks the cache first. On a miss it reads from the database, then stores the result in the cache for next time. Only data that is actually read gets cached.

With write-through, every write goes to the cache and the database together, so the cache is always current but writes are slower. With write-back, writes go to the cache first and reach the database later, which makes writes fast but risks losing data if the cache fails before it writes them out.

## Invalidation and expiry

When the source data changes, cached copies become stale. The simplest protection is a time to live (TTL): each entry expires after a set time, which bounds how stale it can get. Deleting or updating the entry when the data changes keeps it fresher, but every code path that writes the data must remember to do it.

A common approach combines both: invalidate on write, and keep a TTL as a safety net for the writes that were missed.

## Eviction

A cache has limited memory, so when it is full it must evict entries. Least recently used (LRU) eviction removes the entry that has gone longest without being read, on the bet that recent use predicts future use. Least frequently used (LFU) eviction removes the entry read the fewest times.

## Failure modes

A cache stampede happens when a popular entry expires and many requests miss at the same time, all going to the database at once. Remedies include letting only one request rebuild the entry while others wait or get the old value, and adding random jitter to expiry times so many entries don't expire together.

Caching can also hide capacity problems: if the cache goes down or is emptied, by a restart for example, the full load hits a database that may not be able to take it. A cold cache needs to be warmed, or traffic ramped up gradually.
