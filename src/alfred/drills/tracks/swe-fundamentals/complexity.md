# Time and space complexity

## Big O

Big O notation describes how an algorithm's running time or memory grows as the input grows, ignoring constant factors and smaller terms. An algorithm that does 3n + 5 steps is O(n): doubling the input roughly doubles the work. Big O usually describes the worst case unless stated otherwise.

## Common growth rates

From fastest to slowest growing: O(1) constant, such as reading an array element by index; O(log n), such as binary search, which halves the problem each step; O(n), such as a single pass over a list; O(n log n), such as efficient comparison sorts; O(n²), such as comparing every pair; and O(2ⁿ), such as trying every subset.

For a million items, an O(n²) algorithm does about a trillion steps, while O(n log n) does about twenty million.

## Analyzing code

Sequential steps add and the largest term wins: an O(n) loop followed by an O(n²) loop is O(n²). Nested loops multiply: a loop over n items inside another loop over n items is O(n²). A loop that halves the remaining range each time runs O(log n) times.

## Space complexity

Space complexity counts the extra memory an algorithm uses beyond its input. Building a hash set of all n items uses O(n) space; swapping elements in place uses O(1). Recursion uses stack space too: a recursion that goes n calls deep uses O(n) space even if each call stores little.

## Amortized cost

Some operations are usually cheap but occasionally expensive. Appending to a dynamic array is O(1) most of the time, but when the array is full it copies everything into a larger one, which is O(n). Because the array doubles in size each time, the copies are rare enough that the average cost per append, the amortized cost, is still O(1).
