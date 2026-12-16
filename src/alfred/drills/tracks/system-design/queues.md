# Message queues

## Why use a queue

A message queue lets one part of a system hand work to another without waiting for it. The producer adds a message and moves on; a consumer takes it off later. This decouples the two: either side can be scaled, deployed or restarted independently, and a burst of traffic waits in the queue instead of overwhelming the consumers.

Queues suit work that doesn't need an immediate answer, such as sending emails, resizing images or processing uploads.

## Delivery guarantees

At-most-once delivery never redelivers a message, so a message can be lost if a consumer fails part way through. At-least-once delivery redelivers until the consumer acknowledges the message, so nothing is lost, but a message can be processed twice. Most queues offer at-least-once.

Exactly-once delivery across a network is very hard in general. In practice, systems combine at-least-once delivery with consumers that are idempotent, so processing a message twice has the same effect as processing it once.

## Idempotency

A consumer can be made idempotent by giving each message a unique ID and recording which IDs have been processed, skipping any it has seen before. Another way is to make the operation itself safe to repeat, such as setting a value instead of adding to it.

## Ordering

Many queues don't guarantee order across all messages, especially when several consumers work in parallel. Systems such as Kafka guarantee order only within a partition, so messages that must stay in order, such as the events for one account, are sent with the same key to the same partition.

## Failures and backpressure

A message that keeps failing, for example because it is malformed, would be retried forever and hold up other work. After a set number of attempts it is moved to a dead-letter queue, where it can be inspected without blocking the rest.

Queue length is a key signal. A queue that keeps growing means consumers can't keep up: add consumers, make them faster, or slow the producers down, which is called backpressure. A queue absorbs bursts, but it can't fix a consumer that is too slow on average.
