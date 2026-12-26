import re
from collections import Counter
from math import log2
from urllib.parse import urlsplit
from ml.features.url import SUFFIX, url_features

HOST = ("host_length", "host_dots", "host_hyphens", "host_digit_ratio",
        "ip_literal", "idna_host", "suffix_known", "subdomain_depth")
RICH = HOST + ("entropy", "unique_ratio", "digit_run", "consonant_run",
               "registered_length", "max_subdomain", "vowel_ratio", "repeat_ratio", "transitions")
VERSION = "hostname-v2"

def host_text(value: str) -> str:
    host = urlsplit(value).hostname.removesuffix(".").encode("idna").decode("ascii").lower()
    return host.removeprefix("www.")

def hostname_features(value: str) -> dict[str, float | int]:
    base = url_features(value)
    host = urlsplit(value).hostname.removesuffix(".").encode("idna").decode("ascii").lower()
    parsed = None if base["ip_literal"] else SUFFIX(host)
    registered = parsed.top_domain_under_public_suffix if parsed else ""
    sub = parsed.subdomain if registered else ""
    n = len(host)
    counts = Counter(host)
    pairs = list(zip(host, host[1:]))
    return {**{k: base[k] for k in HOST},
            "entropy": -sum(c / n * log2(c / n) for c in counts.values()),
            "unique_ratio": len(counts) / n,
            "digit_run": max(map(len, re.findall(r"[0-9]+", host)), default=0),
            "consonant_run": max(map(len, re.findall("[b-df-hj-np-tv-z]+", host)), default=0),
            "registered_length": len(registered),
            "max_subdomain": max(map(len, sub.split("."))),
            "vowel_ratio": sum(c in "aeiou" for c in host) / n,
            "repeat_ratio": sum(a == b for a, b in pairs) / max(1, n - 1),
            "transitions": sum(a.isalpha() and b.isdigit() or a.isdigit() and b.isalpha()
                               for a, b in pairs)}