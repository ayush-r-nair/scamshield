import json
import socket
import pytest
import tldextract
from ml.features.url import FEATURE_NAMES, InvalidURL, url_features
from ml.preprocessing.clean import sha
from ml.training.audit_url import audit_training

def test_offline_structure(monkeypatch):
    def blocked(*args, **kwargs):
        pytest.fail("Network access attempted")

    monkeypatch.setattr(socket, "getaddrinfo", blocked)
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr("ml.features.url.SUFFIX",
                        tldextract.TLDExtract(suffix_list_urls=(), cache_dir=None))
    url = "https://user@a.b.example.co.uk:8443/a//b%20c?q=1&z=2#abc"
    f = url_features(url)
    assert tuple(f) == FEATURE_NAMES and len(f) == 19
    assert f == url_features(url)
    assert f["subdomain_depth"] == f["path_depth"] == f["query_fields"] == 2
    assert f["userinfo"] == f["nonstandard_port"] == f["escape_count"] == 1
    assert f["fragment_length"] == 3 and f["host_digit_ratio"] == 0
    assert url_features("http://192.0.2.1:80/")["ip_literal"] == 1
    assert url_features("https://[2001:db8::1]/")["ip_literal"] == 1
    assert url_features("https://example.invalid/?a=@")["userinfo"] == 0
    assert url_features("https://example.invalid/")["suffix_known"] == 0
    for host in ("bücher.example", "xn--bcher-kva.example"):
        assert url_features(f"https://{host}/")["idna_host"] == 1

@pytest.mark.parametrize("value", [
    None, "", "example.org", "file:///example", "http://.", "http://a..b/",
    "https://example.org:65536", "https://[::1]bad", "http://a@b@c/",
    "http://example.org/\n", "http://example.org/%G0", "http://a/" + "x" * 8192,
])
def test_rejected(value):
    with pytest.raises(InvalidURL):
        url_features(value)

def test_training_only(tmp_path):
    records, manifest = tmp_path / "url.jsonl", tmp_path / "splits.csv"
    manifest.write_text("dataset,id,group,split\nsms,1,g,validation\nurl,1,g,train\n"
                        "url,2,h,train\nurl,3,i,test\nurl,4,,excluded\nurl,5,j,validation\n")
    rows = [dict(id=1, URL="https://example.org/private", label="0"),
            dict(id=2, URL="invalid", label="1"), dict(id=3), dict(id=4), dict(id=5)]
    records.write_text("\n".join(map(json.dumps, rows)))
    audit = dict(manifest_sha256=sha(manifest), cleaned_sha256={"url": sha(records)},
                 suffix_package=tldextract.__version__,
                 class_counts={"url": {"train": {"0": 1, "1": 1}}})
    result = audit_training(tmp_path, audit)
    assert "private" not in json.dumps(result, allow_nan=False)
    assert result["classes"]["phishing"]["accepted"] == 1
    assert result["classes"]["legitimate"]["rejected"] == {"scheme_or_host": 1}
    manifest.write_text(manifest.read_text().replace("3,i,test", "3,g,test"))
    with pytest.raises(ValueError, match="checksum"):
        audit_training(tmp_path, audit)
    audit["manifest_sha256"] = sha(manifest)
    with pytest.raises(ValueError, match="overlapping"):
        audit_training(tmp_path, audit)