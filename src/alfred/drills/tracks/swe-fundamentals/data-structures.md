# Data structures

## Arrays and linked lists

An array stores elements next to each other in memory, so reading any element by index is O(1), but inserting or deleting in the middle is O(n) because later elements shift. A linked list stores each element with a pointer to the next, so inserting or deleting at a known node is O(1), but reaching the i-th element means walking from the head, which is O(n). Arrays are also faster in practice because neighboring elements share cache lines.

## Hash tables

A hash table maps keys to values by hashing each key to a bucket. Lookups, inserts and deletes take O(1) on average. When two keys hash to the same bucket, a collision, the table must handle both; with a poor hash function or too full a table, operations degrade toward O(n). Tables resize as they fill to keep collisions rare. Hash tables don't keep keys in order.

## Stacks and queues

A stack is last in, first out: push and pop at the same end, as in undo history or a function call stack. A queue is first in, first out: add at the back and remove from the front, as in processing tasks in arrival order or breadth-first search. Both support their main operations in O(1).

## Trees and heaps

A binary search tree keeps smaller keys to the left and larger to the right, so lookups follow one path from the root. A balanced tree keeps that path O(log n) and keeps keys in sorted order; an unbalanced one can degrade into a list with O(n) lookups.

A heap keeps the smallest (or largest) element at the top. Reading it is O(1), and inserting or removing the top is O(log n), which makes heaps the usual way to build a priority queue or find the k largest items.

## Graphs

A graph is a set of nodes connected by edges, which may be directed or weighted. It can be stored as an adjacency list, a list of neighbors for each node, which suits sparse graphs, or an adjacency matrix, an n-by-n grid, which answers whether two nodes are connected in O(1) but uses O(n²) space.
