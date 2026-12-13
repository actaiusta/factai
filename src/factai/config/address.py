"""The address of a model service chosen by the user, read as it is written."""

import ipaddress
import re
from dataclasses import dataclass

_NAME = r"[a-z0-9_][a-z0-9_.-]{0,252}"
_IPV6 = r"[0-9a-f:.]{2,45}"
# Scheme, host, port and path only. User and password, query and fragment are where
# two programs disagree on which host an address names; the path has no backslash
# because some read it as a slash.
_ADDRESS = re.compile(
    rf"(?P<scheme>https?)://(?:\[(?P<ipv6>{_IPV6})\]|(?P<name>{_NAME}))"
    r"(?::(?P<port>[0-9]{1,5}))?(?:/[!-\"$->@-\[\]-~]*)?",
    re.IGNORECASE,
)
_HOST_NAME = re.compile(_NAME, re.IGNORECASE)
_HOST_IPV6 = re.compile(_IPV6, re.IGNORECASE)
_LOOPBACK_IPV4 = ipaddress.IPv4Network("127.0.0.0/8")
_HIGHEST_PORT = 65535


@dataclass(frozen=True)
class ServiceAddress:
    """Where a model service is reached."""

    url: str
    # Lower case, without the brackets of an IPv6 address.
    host: str
    encrypted: bool
    # The host is this machine: a request to it must not go through a proxy.
    loopback: bool


def service_address(text: object) -> ServiceAddress:
    """Read an address; raise ValueError, without the text, if it is not one."""
    found = _ADDRESS.fullmatch(text) if isinstance(text, str) else None
    if found is None:
        raise ValueError("not the address of a service")
    if found["port"] is not None and not 0 < int(found["port"]) <= _HIGHEST_PORT:
        raise ValueError("not a port")
    if found["ipv6"] is not None:
        host = _ipv6_address(found["ipv6"])
    else:
        host = found["name"].lower()
    return ServiceAddress(
        url=found.string,
        host=host,
        encrypted=found["scheme"].lower() == "https",
        loopback=_is_loopback(host),
    )


def written_host(text: str) -> str:
    """Return a host name or address in lower case; raise ValueError if it is neither."""
    if _HOST_NAME.fullmatch(text) is not None:
        return text.lower()
    if _HOST_IPV6.fullmatch(text) is not None:
        return _ipv6_address(text)
    raise ValueError("not a host")


def _ipv6_address(text: str) -> str:
    ipaddress.IPv6Address(text)
    return text.lower()


def _is_loopback(host: str) -> bool:
    # Only the spellings every program reads the same way: `127.1` or `2130706433`
    # reach this machine with some resolvers and another one with others.
    if host in ("localhost", "::1"):
        return True
    try:
        return ipaddress.IPv4Address(host) in _LOOPBACK_IPV4
    except ipaddress.AddressValueError:
        return False
