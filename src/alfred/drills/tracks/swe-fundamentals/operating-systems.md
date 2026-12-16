# Operating systems

## Processes and threads

A process is a running program with its own memory space; one process can't read another's memory without the operating system's help. A thread is a path of execution inside a process; threads of the same process share its memory, which makes communication between them cheap but makes shared data a source of bugs. Creating and switching between threads is cheaper than between processes.

## Context switching and scheduling

A CPU core runs one thread at a time. The scheduler switches between runnable threads to share the cores, saving one thread's state and loading another's. Each context switch has a cost, and switching between processes also loses cached memory mappings, so a system with far more busy threads than cores spends more time switching.

## Virtual memory

Each process sees its own virtual address space, which the operating system maps to physical memory in fixed-size pages. This isolates processes from each other and lets the system use more memory than physically exists by moving rarely used pages to disk. When a program touches a page that isn't in memory, a page fault loads it, which is slow; heavy paging, called thrashing, can make a system crawl.

## Stack and heap

Each thread has a stack for function calls: local variables and return addresses, allocated and freed automatically as functions return. The heap holds memory allocated at runtime that outlives a single function call; it is managed by the program or a garbage collector. Very deep recursion can overflow the stack.

## System calls and I/O

Programs ask the operating system to do privileged work, such as reading files or opening network connections, through system calls. Blocking I/O makes the calling thread wait until the operation finishes. Non-blocking or asynchronous I/O lets one thread start many operations and handle each as it completes, which is how event loops serve many connections with few threads.
