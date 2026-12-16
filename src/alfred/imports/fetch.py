"""Fetching public web pages, safely.

A user gives Alfred a link and the server fetches it, so a link must never reach the
server's own network: an address like http://localhost:5432 or the cloud metadata service
at 169.254.169.254 would let a user probe or read internal services (server-side request
forgery). So every request, and every redirect, is checked:

- http or https only, on the default port;
- the host must resolve to public addresses only;
- redirects are followed one at a time (at most 5), each checked again;
- the body is read in chunks and cut off past a size limit, and each request has a timeout.

Known gap: the host is resolved to check it, then httpx resolves it again to connect, so a
DNS server that answers differently the second time (DNS rebinding) could slip through.
Closing it needs network rules on the worker (no route to private addresses), planned with
the sandboxed worker in Phase 5. Until then the app runs on localhost only.
"""

import ipaddress
import socket
from collections.abc import Callable, Mapping
from dataclasses import dataclass

import httpx

USER_AGENT = "Alfred/0.1 (study tool; reads pages its user asked for)"
MB = 1024 * 1024

Resolver = Callable[[str], list[str]]

_REDIRECTS = {301, 302, 303, 307, 308}


class FetchError(Exception):
    """A page couldn't be fetched. The message can be shown to the user as it is."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class Response:
    url: str  # after redirects
    content_type: str  # e.g. "text/html", without parameters
    body: bytes
    headers: Mapping[str, str]


def resolve(host: str) -> list[str]:
    """All the addresses a host name resolves to."""
    try:
        infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    except (socket.gaierror, UnicodeError) as e:
        raise FetchError(f"Couldn't find {host}.") from e
    return [str(info[4][0]) for info in infos]


class Fetcher:
    def __init__(
        self,
        client: httpx.Client | None = None,
        resolver: Resolver = resolve,
        *,
        max_bytes: int = 20 * MB,
        timeout: float = 15.0,
        max_redirects: int = 5,
    ) -> None:
        self._client = client or httpx.Client()
        self._resolve = resolver
        self.max_bytes = max_bytes
        self._timeout = timeout
        self._max_redirects = max_redirects

    def get(self, url: str, headers: Mapping[str, str] | None = None) -> Response:
        target = httpx.URL(url)
        for _ in range(self._max_redirects + 1):
            self._check(target)
            try:
                with self._client.stream(
                    "GET",
                    target,
                    headers={"User-Agent": USER_AGENT, **(headers or {})},
                    follow_redirects=False,
                    timeout=self._timeout,
                ) as response:
                    if response.status_code in _REDIRECTS and "location" in response.headers:
                        target = target.join(response.headers["location"])
                        continue
                    if response.status_code >= 400:
                        raise FetchError(_status_message(target, response), response.status_code)
                    body = self._read(target, response)
                    content_type = response.headers.get("content-type", "")
                    return Response(
                        url=str(target),
                        content_type=content_type.split(";")[0].strip().lower(),
                        body=body,
                        headers=dict(response.headers),
                    )
            except httpx.TimeoutException as e:
                raise FetchError(f"{_show(target)} took too long to answer.") from e
            except httpx.HTTPError as e:
                raise FetchError(f"Couldn't connect to {target.host}.") from e
        raise FetchError(f"{_show(httpx.URL(url))} redirects too many times.")

    def _check(self, url: httpx.URL) -> None:
        """Refuse anything but a public web address. See the module docstring for why."""
        if url.scheme not in ("http", "https") or not url.host:
            raise FetchError(f"{_show(url)} is not a web address (http or https).")
        if url.port is not None:  # httpx leaves out default ports
            raise FetchError(f"{_show(url)} uses an unusual port; only 80 and 443 are allowed.")
        addresses = [url.host] if _is_ip(url.host) else self._resolve(url.host)
        if not addresses or not all(_is_public(a) for a in addresses):
            raise FetchError(f"{url.host} is not a public address.")

    def _read(self, url: httpx.URL, response: httpx.Response) -> bytes:
        declared = response.headers.get("content-length", "")
        if declared.isdigit() and int(declared) > self.max_bytes:
            raise FetchError(_too_large(url, self.max_bytes))
        chunks: list[bytes] = []
        size = 0
        for chunk in response.iter_bytes():
            size += len(chunk)
            if size > self.max_bytes:
                raise FetchError(_too_large(url, self.max_bytes))
            chunks.append(chunk)
        return b"".join(chunks)


def _is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False
    return True


def _is_public(address: str) -> bool:
    ip = ipaddress.ip_address(address.split("%")[0])  # drop an IPv6 zone ("fe80::1%eth0")
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:  # "::ffff:127.0.0.1"
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


def _show(url: httpx.URL) -> str:
    """The address as a person would write it, for messages."""
    return f"{url.host}{url.raw_path.decode('ascii', 'replace')}".rstrip("/") or str(url)


def _status_message(url: httpx.URL, response: httpx.Response) -> str:
    if response.status_code == 404:
        return f"{_show(url)} was not found (404)."
    return f"{_show(url)} answered with an error ({response.status_code})."


def _too_large(url: httpx.URL, limit: int) -> str:
    return f"{_show(url)} is larger than the {limit // MB} MB limit."
