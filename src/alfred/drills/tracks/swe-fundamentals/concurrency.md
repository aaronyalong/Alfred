# Concurrency

## Concurrency and parallelism

Concurrency means several tasks are in progress at once, taking turns; parallelism means tasks literally run at the same moment on different cores. A single-core machine can be concurrent but not parallel. I/O-bound work, which mostly waits on networks or disks, benefits from concurrency; CPU-bound work needs parallelism to go faster.

## Race conditions

A race condition happens when the result depends on the timing of threads that share data. Incrementing a shared counter reads the value, adds one and writes it back; if two threads read the same value before either writes, one increment is lost. Such bugs are hard to reproduce because they depend on timing.

## Locks

A lock (mutex) lets only one thread at a time run a critical section that touches shared data. Locks fix races but cost performance when threads wait on each other, so critical sections should be short. Atomic operations, such as an atomic increment, avoid a lock for single simple updates.

## Deadlocks

A deadlock happens when threads each hold a lock while waiting for one another holds, so none can continue. The classic case: thread A holds lock 1 and waits for lock 2 while thread B holds lock 2 and waits for lock 1. The usual prevention is to always acquire locks in the same global order; timeouts on lock acquisition are another.

## Async and event loops

In async code, such as Python's asyncio or JavaScript, a single thread runs an event loop that switches between tasks whenever one waits on I/O. This handles many I/O-bound tasks with little overhead, but one task doing slow CPU work blocks every other task on the loop, so heavy computation belongs in a separate thread or process.
