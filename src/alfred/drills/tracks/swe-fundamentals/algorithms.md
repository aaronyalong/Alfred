# Algorithm patterns

## Sorting and binary search

Efficient comparison sorts such as merge sort and quicksort take O(n log n). Merge sort always does, and is stable, keeping equal elements in their original order; quicksort is usually faster in practice but O(n²) in its worst case.

Binary search finds a value in a sorted array in O(log n) by checking the middle and discarding the half that can't contain it. It only works on sorted data.

## Two pointers and sliding windows

Two pointers move through a sequence from both ends, or at different speeds, to avoid checking every pair: finding two numbers in a sorted array that add up to a target takes O(n) instead of O(n²). A sliding window keeps a range of the sequence and moves its ends, such as finding the longest substring without repeated characters in one pass.

## Breadth-first and depth-first search

Breadth-first search (BFS) explores a graph level by level using a queue, so it finds the shortest path in an unweighted graph. Depth-first search (DFS) follows one path as deep as it can before backtracking, using recursion or a stack; it suits exploring all paths, detecting cycles and ordering dependencies. Both visit each node and edge once, O(V + E), and must track visited nodes so cycles don't loop forever.

For shortest paths in a graph with non-negative edge weights, Dijkstra's algorithm uses a priority queue.

## Dynamic programming

Dynamic programming solves problems whose solution is built from solutions to overlapping subproblems. Instead of recomputing the same subproblem, it stores each answer, either top-down with memoization or bottom-up by filling a table. Computing the n-th Fibonacci number naively takes exponential time; storing each value makes it O(n).

## Greedy algorithms

A greedy algorithm makes the locally best choice at each step and never revisits it. It is simple and fast but correct only for problems where local choices lead to the global optimum, such as scheduling the most non-overlapping meetings by always picking the one that ends first. For many problems, such as making change with arbitrary coin values, greedy gives wrong answers and dynamic programming is needed.
