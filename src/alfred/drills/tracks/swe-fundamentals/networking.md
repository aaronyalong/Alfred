# Networking

## TCP and UDP

TCP gives a reliable, ordered stream of bytes: it sets up a connection with a handshake, retransmits lost packets and controls its sending rate to avoid congestion. UDP sends independent packets with no connection, no ordering and no retransmission, which makes it lighter and faster; applications such as video calls and games use it when a late packet is worthless anyway.

## DNS

The Domain Name System turns names such as example.com into IP addresses. A lookup goes through resolvers that cache answers for a time set by each record's TTL (time to live). Because of caching, a DNS change can take up to the TTL to reach everyone.

## HTTP

HTTP is the request-response protocol of the web, carried over TCP (or over QUIC for HTTP/3). HTTP/1.1 handles one request at a time per connection; HTTP/2 multiplexes many requests over one connection. HTTP itself is stateless: each request carries what the server needs, such as a cookie or token, to know who is asking.

## TLS and HTTPS

HTTPS is HTTP over TLS, which encrypts traffic and lets the client verify the server's identity through a certificate signed by a trusted authority. TLS adds a handshake when a connection opens, which is one reason reusing connections matters.

## What happens when you load a page

The browser resolves the domain with DNS, opens a TCP connection to the server, performs the TLS handshake, sends the HTTP request, and receives the response, then parses the HTML and requests the scripts, styles and images it refers to. Each step adds latency, which is why caching, CDNs and connection reuse speed pages up.
