# Rate limiting

## Why limit

Rate limiting caps how many requests a client can make in a period, such as 100 requests a minute per API key. It protects a service from overload, whether from a bug, a misbehaving client or an attack, keeps one heavy user from crowding out the others, and controls costs.

A limited request is usually rejected with HTTP status 429, Too Many Requests, often with a Retry-After header saying when to try again.

## Fixed and sliding windows

A fixed window counter counts requests in each calendar minute and resets at the boundary. It is simple and cheap, but it allows bursts at the edges: a client can send a full allowance at the end of one minute and another at the start of the next, twice the limit within a few seconds.

A sliding window smooths this by counting requests over the last minute at any moment, either by keeping a log of request times or by weighting the previous window's count.

## Token bucket

A token bucket holds up to a set number of tokens and refills at a steady rate. Each request takes a token, and a request that finds the bucket empty is rejected. The bucket's size sets how big a burst is allowed, and the refill rate sets the average rate.

A leaky bucket is the mirror image: requests enter a queue that drains at a fixed rate, which smooths traffic into an even flow but delays requests instead of allowing bursts.

## Distributed rate limiting

When a service runs on many servers, a limit kept in each server's memory doesn't hold across them: a client spread over ten servers gets ten times the limit. A shared counter, often in Redis with atomic increments, enforces one limit across all servers.

The shared store adds a network call to each request and becomes a dependency. A common compromise is to count locally and sync with the shared store periodically, which accepts a small overshoot in exchange for speed.

## Clients and retries

Clients should treat a 429 as a signal to slow down: wait as long as Retry-After says, or back off exponentially, waiting longer after each failure, with random jitter so many clients don't retry at the same moment.
