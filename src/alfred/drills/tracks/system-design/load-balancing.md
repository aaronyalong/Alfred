# Load balancing

## What a load balancer does

A load balancer sits in front of a group of servers and spreads incoming requests across them. It lets a service scale horizontally, by adding servers instead of buying a bigger one, and it keeps the service up when one server fails, because traffic is sent only to the servers that are healthy.

Clients connect to one address, the load balancer's, so servers can be added, removed or replaced without clients noticing.

## Layer 4 and layer 7

A layer 4 load balancer works at the transport level: it forwards TCP or UDP connections based on addresses and ports, without reading their content. It is fast and simple, but it can't route by URL or header.

A layer 7 load balancer understands the application protocol, usually HTTP. It can route by path, host or header, for example sending /api requests to one group of servers and images to another, and it can terminate TLS. Reading each request takes more work than forwarding connections.

## Balancing algorithms

Round robin sends each new request to the next server in turn. It works well when the servers are alike and requests cost about the same.

Least connections sends a request to the server with the fewest open connections, which adapts better when some requests take much longer than others. Weighted variants give more traffic to bigger servers.

Hashing on a key, such as the client's IP address or a user ID, sends the same client to the same server every time. Consistent hashing keeps most of those assignments in place when a server is added or removed, instead of reshuffling almost everyone.

## Health checks

A load balancer checks its servers regularly, for example by requesting a health endpoint every few seconds, and stops sending traffic to a server that fails several checks in a row. When the server passes again, it is added back.

A health check should test what matters without being fragile. If it depends on a shared database, a brief database problem can mark every server unhealthy at once and take the whole service down.

## Sticky sessions and statelessness

Sticky sessions send a user's requests to the same server, which is needed when session data is kept in that server's memory. They make balancing uneven, and a user's session is lost when their server goes down.

The usual alternative is stateless servers: session data lives in a shared store such as Redis or a database, or in a signed token the client sends, so any server can handle any request.
