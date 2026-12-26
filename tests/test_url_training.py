import json
import numpy as np
import pytest
import tldextract
from ml.preprocessing.clean import sha
from ml.training.url import HOST, compare, load_data, metrics

def test_synthetic_url_experiments(tmp_path):
    records, manifest = tmp_path / "url.jsonl", tmp_path / "splits.csv"
    lines = ["dataset,id,group,split", "sms,1,g0,test", "url,0,g0,test", "url,1,,excluded"]
    rows = [dict(id=0), dict(id=1)]  # No features or labels available on locked rows.
    counts = {}
    for part, n in (("train", 60), ("validation", 10)):
        counts[part] = {"0": n, "1": n}
        for i in range(n):
            for code, host in (("0", "a-b-123.example.org/private"), ("1", "www.example.net")):
                key = len(rows)
                lines.append(f"url,{key},g{key},{part}")
                rows.append(dict(id=key, label=code, URL=f"https://x{key}.{host}"))
    manifest.write_text("\n".join(lines))
    records.write_text("\n".join(map(json.dumps, rows)))
    audit = dict(manifest_sha256=sha(manifest), cleaned_sha256={"url": sha(records)},
                 suffix_package=tldextract.__version__, class_counts={"url": counts})
    train, val = load_data(tmp_path, audit)
    assert train[0].shape == (120, 19) and val[0].shape == (20, 19)
    assert val[1].tolist() == [1, 0] * 10
    results = compare(train, val)
    assert set(results) == {f"{view}_{alg}" for view in ("host", "full")
                            for alg in ("lr", "rf", "hist")}
    assert "example.org" not in json.dumps(results, allow_nan=False)
    for name, result in results.items():
        assert sum(map(sum, result["confusion"])) == 20
        assert set(result["mean_ap_drop"]) == set(result["features"])
        if name.startswith("host"):
            assert result["features"] == HOST and len(HOST) == 8
            for change in result["synthetic"]["variants"].values():
                assert change["max_abs_change"] == 0
    records.write_text(records.read_text().replace("https://", "invalid://", 1))
    with pytest.raises(ValueError, match="checksum"):
        load_data(tmp_path, audit)
    audit["cleaned_sha256"]["url"] = sha(records)
    with pytest.raises(ValueError, match="Unavailable URL in train"):
        load_data(tmp_path, audit)

def test_phishing_threshold_and_false_positive_rate():
    result = metrics(np.array([0, 0, 1, 1]), np.array([.1, .6, .5, .8]))
    assert result["confusion"] == [[1, 1], [0, 2]]
    assert result["false_positive_rate"] == .5
    assert result["report"]["phishing"]["recall"] == 1