import re
from ipaddress import ip_address
from urllib.parse import urlsplit
import tldextract

SUFFIX = tldextract.TLDExtract(suffix_list_urls=(), cache_dir=None)
LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
BAD_ESCAPE = re.compile(r"%(?![0-9a-fA-F]{2})")
VERSION = "url-lexical-v1"

class InvalidURL(ValueError):
    """The exception contains only a fixed reason code."""

def host_features(host: str) -> dict[str, int]:
    try:
        address = ip_address(host)
    except ValueError:
        address = None
    if address is not None:
        return dict(ip_literal=1, idna_host=0, suffix_known=0, subdomain_depth=0)
    try:
        ascii_host = host.encode("idna").decode("ascii").lower()
        labels = ascii_host.split(".")
        if (len(ascii_host) > 253 or not all(LABEL.fullmatch(x) for x in labels)
                or all(x.isdigit() for x in labels)):
            raise InvalidURL("host")
        idna = any(x.startswith("xn--") for x in labels)
        if idna:
            ascii_host.encode("ascii").decode("idna")
    except UnicodeError:
        raise InvalidURL("idna") from None
    parsed = SUFFIX(ascii_host)
    depth = len(parsed.subdomain.split(".")) if parsed.suffix and parsed.subdomain else 0
    return dict(ip_literal=0, idna_host=int(idna), suffix_known=int(bool(parsed.suffix)),
                subdomain_depth=depth)

def url_features(value: str) -> dict[str, int | float]:
    """Return ordered numeric features or reject without echoing the input."""
    if not isinstance(value, str) or not 1 <= len(value) <= 8192:
        raise InvalidURL("size_or_type")
    if "\\" in value or any(c.isspace() or not c.isprintable() for c in value):
        raise InvalidURL("characters")
    if BAD_ESCAPE.search(value):
        raise InvalidURL("escape")
    try:
        parts = urlsplit(value)
        host, port = parts.hostname, parts.port
    except ValueError:
        raise InvalidURL("authority") from None
    if parts.scheme not in ("http", "https") or not host:
        raise InvalidURL("scheme_or_host")
    authority = parts.netloc.rsplit("@", 1)[-1]
    if (parts.netloc.count("@") > 1 or authority.endswith(":") or "%" in host
            or host.endswith("..") or port == 0):
        raise InvalidURL("authority")
    if "[" in authority and not re.fullmatch(r"\[[0-9a-fA-F:.]+\](?::[0-9]+)?", authority):
        raise InvalidURL("authority")
    host = host.removesuffix(".")
    structure = host_features(host)
    default_port = 443 if parts.scheme == "https" else 80
    return {
        "url_length": len(value),
        "host_length": len(host),
        "path_length": len(parts.path),
        "query_length": len(parts.query),
        "fragment_length": len(parts.fragment),
        "path_depth": sum(bool(x) for x in parts.path.split("/")),
        "query_fields": sum(bool(x) for x in parts.query.split("&")),
        "host_dots": host.count("."),
        "host_hyphens": host.count("-"),
        "host_digit_ratio": sum(c.isdigit() for c in host) / len(host),
        "digit_ratio": sum(c.isdigit() for c in value) / len(value),
        "escape_count": value.count("%"),
        "https": int(parts.scheme == "https"),
        "userinfo": int("@" in parts.netloc),
        "nonstandard_port": int(port is not None and port != default_port),
        **structure,
    }

FEATURE_NAMES = tuple(url_features("https://example.org/"))