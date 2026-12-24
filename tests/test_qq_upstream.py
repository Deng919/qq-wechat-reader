import json
import threading
import time
from types import SimpleNamespace

from qq_wechat_reader import qq_upstream as upstream


def settings_for(tmp_path):
    return {
        "store_path": str(tmp_path / "reader.sqlite"),
        "qq_upstream_interval_seconds": 15,
        "sources": [{"kind": "qq", "source_id": "qq-local", "account_id": "10001",
                     "db_dir": str(tmp_path / "snapshots")}],
    }


def test_once_writes_status_and_calls_refresh(tmp_path, monkeypatch):
    calls = []

    def fake(source, snapshot_root, cache_owner):
        calls.append((source["account_id"], source["db_dir"], snapshot_root, cache_owner))
        return SimpleNamespace(success=True, files_decrypted=3, files_failed=0,
                               duration_seconds=1.25, message="ok", errors=[])

    monkeypatch.setattr(upstream, "_refresh_source", fake)
    result = upstream.run_qq_upstream(settings_for(tmp_path), once=True)
    assert result[0]["success"] and result[0]["files_decrypted"] == 3
    status = json.loads((tmp_path / "qq-upstream-status.json").read_text(encoding="utf-8"))
    assert status["state"] == "running" and status["sources"][0]["source_id"] == "qq-local"
    assert status["last_success_at"] and status["updated_at"]
    assert calls == [("10001", str(tmp_path / "snapshots"), tmp_path / "qq-upstream-snapshots", tmp_path)]


def test_failure_keeps_previous_success(tmp_path, monkeypatch):
    status = tmp_path / "qq-upstream-status.json"
    status.write_text(json.dumps({"last_success_at": "2026-12-20T00:00:00+00:00"}), encoding="utf-8")

    def boom(*args):
        raise RuntimeError("no key")

    monkeypatch.setattr(upstream, "_refresh_source", boom)
    result = upstream.run_qq_upstream(settings_for(tmp_path), once=True)
    assert not result[0]["success"]
    data = json.loads(status.read_text(encoding="utf-8"))
    assert data["state"] == "error"
    assert data["last_success_at"] == "2026-12-20T00:00:00+00:00"
    assert "no key" in data["sources"][0]["errors"][0]


def test_no_qq_source_is_rejected(tmp_path):
    try:
        upstream.run_qq_upstream({"store_path": str(tmp_path / "reader.sqlite"), "sources": []}, once=True)
    except ValueError as exc:
        assert "QQ" in str(exc)
    else:
        raise AssertionError("expected ValueError")


def test_pipeline_lock_serializes_holders(tmp_path):
    from qq_wechat_reader.pipeline_lock import pipeline_lock

    settings = {"store_path": str(tmp_path / "reader.sqlite")}
    seen = []

    def second():
        with pipeline_lock(settings):
            seen.append("acquired")

    with pipeline_lock(settings):
        thread = threading.Thread(target=second)
        thread.start()
        time.sleep(0.3)
        assert not seen
    thread.join(5)
    assert seen == ["acquired"]
