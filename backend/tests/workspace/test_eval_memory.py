import json
import sys
from types import SimpleNamespace

import pytest
from evals import runner


@pytest.mark.parametrize(
    "platform, raw, expected",
    [
        ("linux", 2048, 2.0),
        ("darwin", 2097152, 2.0),
        ("win32", None, None),
    ],
)
def test_client_peak_is_reported_once_per_run(
    monkeypatch, tmp_path, platform, raw, expected
):
    def usage(who):
        assert who == 0
        return SimpleNamespace(ru_maxrss=raw)

    resource = SimpleNamespace(RUSAGE_SELF=0, getrusage=usage) if raw else None
    monkeypatch.setitem(sys.modules, "resource", resource)
    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.setattr(sys, "argv", ["runner", "--output", str(tmp_path)])
    runner.main()
    report = json.loads((tmp_path / "rules-test.json").read_text())
    assert report["summary"]["client_peak_rss_mib"] == expected
    assert all(
        "client_peak_rss_mib" not in domain for domain in report["domains"].values()
    )
    assert "client_peak_rss_mib" in (tmp_path / "rules-test.md").read_text()
