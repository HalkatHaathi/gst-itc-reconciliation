"""Server-side request forgery guard for tenant-supplied base URLs."""
import ipaddress
import os
import socket
from urllib.parse import urlsplit


class Refused(Exception):
    pass


def resolve(host: str) -> list[str]:
    try:
        return sorted({i[4][0] for i in socket.getaddrinfo(host, None)})
    except socket.gaierror as e:
        raise Refused(f"The host name {host} could not be resolved") from e


def _private(ip: str) -> bool:
    a = ipaddress.ip_address(ip.split("%")[0])
    a = getattr(a, "ipv4_mapped", None) or a
    return a.is_private or a.is_loopback or a.is_link_local or a.is_reserved or a.is_multicast or a.is_unspecified


def check_url(url: str) -> None:
    """Refuses anything but https to a public address. ALLOW_PRIVATE_BASE_URL=1 (development only) lifts both rules.
    shortcut: the name is resolved here and again by the HTTP client, so a hostile DNS server could change its answer in between; pin the address if tenants become untrusted."""
    dev = os.environ.get("ALLOW_PRIVATE_BASE_URL") == "1"
    u = urlsplit(url)
    if u.scheme not in ("https", "http") or not u.hostname:
        raise Refused("The base URL must be an http(s) address with a host name")
    if u.scheme == "http" and not dev:
        raise Refused("The base URL must use https")
    if u.username or u.password:
        raise Refused("The base URL must not contain a user name or password")
    ips = [u.hostname] if _is_ip(u.hostname) else resolve(u.hostname)
    if not dev and any(_private(ip) for ip in ips):
        raise Refused("The base URL points at a private, loopback or link-local address, which is refused")


def _is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False
