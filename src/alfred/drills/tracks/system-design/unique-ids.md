# Unique IDs

## Auto-increment IDs

A single database can hand out IDs from a counter: 1, 2, 3. They are short, sortable and simple, but the counter lives in one place, so it becomes a bottleneck and a single point of failure when many machines create records. Sequential IDs also leak information: anyone can guess other IDs and estimate how many records exist.

## UUIDs

A UUID is a 128-bit identifier that any machine can generate on its own without coordination; random UUIDs (version 4) collide with negligible probability. Their downsides are size and order: they are long, and random ones scatter inserts across a B-tree index, which hurts write performance.

UUID version 7 starts with a timestamp, so new IDs sort roughly by creation time and inserts land near each other in the index.

## Snowflake-style IDs

Snowflake-style IDs pack a timestamp, a machine ID and a per-machine sequence number into 64 bits. Each machine generates IDs on its own, the IDs fit in a standard integer column, and they sort roughly by time.

They depend on clocks: if a machine's clock moves backwards, it could produce duplicate IDs, so generators refuse to issue IDs until the clock catches up.

## Choosing

Use database auto-increment while one database is enough. Use time-ordered IDs, such as UUIDv7 or Snowflake-style IDs, when many machines create records and the IDs are indexed. Don't expose sequential IDs in public URLs where guessing them matters.
