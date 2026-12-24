import ipaddress
import socket
from urllib.parse import urlsplit


def is_private_address(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_url(url: str, allow_private_network: bool) -> None:
    parsed = urlsplit(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("Only HTTP and HTTPS URLs are allowed")
    if allow_private_network:
        return
    try:
        ipaddress.ip_address(parsed.hostname)
        host_is_private = is_private_address(parsed.hostname)
    except ValueError:
        host_is_private = parsed.hostname.lower() == "localhost"
        if not host_is_private:
            try:
                addresses = socket.getaddrinfo(parsed.hostname, None)
                host_is_private = any(
                    is_private_address(info[4][0])
                    for info in addresses
                )
            except socket.gaierror:
                host_is_private = False
    if host_is_private:
        raise ValueError("Private and loopback network targets are blocked")
