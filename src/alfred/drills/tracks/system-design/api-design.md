# API design

## REST basics

A REST API models data as resources with URLs, such as /users/42/orders, and uses HTTP methods for actions: GET reads, POST creates, PUT replaces, PATCH updates part of a resource and DELETE removes it. Status codes report the outcome: 2xx for success, 4xx for errors the client caused, and 5xx for errors on the server.

## Idempotent methods

An operation is idempotent if doing it twice has the same effect as doing it once. GET, PUT and DELETE are idempotent by definition, so clients can safely retry them after a timeout. POST is not: retrying a POST that created an order can create a second order.

To make creation safe to retry, APIs accept an idempotency key: the client sends a unique key with the request, and the server returns the original result if it sees the same key again instead of acting twice.

## Pagination

Endpoints that return lists should return them in pages. Offset pagination, such as ?offset=40&limit=20, is simple but gets slower for deep pages, and items can be skipped or repeated when rows are added or removed between requests.

Cursor pagination returns an opaque cursor that marks where the last page ended, usually built from a sorted, unique field. It stays fast at any depth and stable while data changes, but it can't jump to an arbitrary page.

## Versioning and compatibility

Once clients depend on an API, changes must not break them. Adding an optional field or a new endpoint is backward compatible; removing or renaming a field, or changing its meaning, is not. Breaking changes go in a new version, for example /v2/, while the old one keeps running until clients have moved.

## REST, GraphQL and gRPC

GraphQL lets the client ask for exactly the fields it needs in one request, which suits apps whose screens need data from several resources, at the cost of harder caching and more complex servers. gRPC uses compact binary messages over HTTP/2 with a schema shared by client and server, which suits fast service-to-service calls more than public web APIs.
