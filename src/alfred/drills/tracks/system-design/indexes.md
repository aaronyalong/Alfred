# Database indexes

## What an index is

An index is a separate data structure that lets the database find rows by a column's value without scanning the whole table, like the index at the back of a book. Without one, a query such as finding a user by email reads every row, which gets slower as the table grows.

## B-trees and hash indexes

Most relational databases use B-tree indexes, which keep values sorted. A B-tree finds a value in a number of steps that grows only with the logarithm of the table size, and because values are sorted it also serves range queries, such as orders between two dates, and ORDER BY.

A hash index maps each value to its rows directly. It is fast for exact matches but can't serve range queries or sorting.

## Composite indexes

An index on several columns, such as (country, city), sorts by the first column, then the second. It serves queries on country alone or on country and city together, but not on city alone, much as a phone book sorted by last name doesn't help find everyone with a given first name. Column order should follow how queries filter.

## The cost of indexes

Indexes are not free. Every insert, update and delete must also update each index on the table, so each one slows writes and uses storage. Index the columns that queries actually filter or sort by, not every column.

## Reading query plans

EXPLAIN shows the plan a database chose for a query, such as whether it used an index or scanned the table. A query that is slow on a large table is often doing a full scan that an index would avoid, or using an index that isn't selective, such as one on a column with only two values.
