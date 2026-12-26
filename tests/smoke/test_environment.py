import socket
import sys
from importlib import import_module
from importlib.metadata import version
from pathlib import Path
import pytest

def test_python_environment():
    assert sys.version_info[:2] == (3, 11)
    assert sys.prefix != sys.base_prefix, "Activate the project virtual environment"

def test_dependencies():
    requirements = Path(__file__).resolve().parents[2] / "requirements.txt"
    for line in requirements.read_text(encoding="utf-8").splitlines():
        pin = line.partition("#")[0].strip()
        if pin:
            package, expected = pin.split("==")
            assert version(package) == expected, package
            import_module({"scikit-learn": "sklearn", "Pillow": "PIL",
                           "python-multipart": "python_multipart"}.get(package, package))

def test_offline_domain_extraction(monkeypatch):
    import tldextract

    def block_network(*args, **kwargs):
        pytest.fail("Unexpected network access during offline extraction")

    monkeypatch.setattr(socket, "getaddrinfo", block_network)
    monkeypatch.setattr(socket.socket, "connect", block_network)
    extract = tldextract.TLDExtract(suffix_list_urls=(), cache_dir=None)
    result = extract("portal.example.org")  # Synthetic test input
    assert (result.subdomain, result.domain, result.suffix) == ("portal", "example", "org")
