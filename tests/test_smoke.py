"""A 的集成冒烟测试：验证 Mock 引擎下 CLI 全流程可跑通。

运行：pytest tests/test_smoke.py -v
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.models import AlgoType
from app.orchestrator import erase_targets, run_export, run_verify, scan_paths
from proof import load_records, verify_records


@pytest.fixture()
def test_dir(tmp_path):
    """白名单外的临时目录会拒绝；这里用项目 samples 目录下的临时文件。"""
    root = Path(__file__).resolve().parent.parent / "samples"
    root.mkdir(exist_ok=True)
    f = root / "_smoke_test.txt"
    f.write_text("smoke test content", encoding="utf-8")
    yield f
    if f.exists():
        f.unlink()


def test_scan_and_token(test_dir):
    result = scan_paths(test_dir.parent, recursive=False)
    assert result.confirm_token
    assert any(item.path == str(test_dir) for item in result.files)


def test_erase_mock_flow(test_dir):
    scan = scan_paths(test_dir.parent, recursive=False)
    records = erase_targets(
        scan, algo=AlgoType.DOD3, rounds=3,
        operator="smoke", confirm_token=scan.confirm_token,
    )
    assert len(records) >= 1
    rec = next(r for r in records if r.file.path == str(test_dir))
    assert rec.file.success
    assert rec.file.sha256_before
    assert rec.prev_hash in ("GENESIS",) or len(rec.prev_hash) == 64
    assert len(rec.record_hash) == 64


def test_verify_chain(test_dir):
    scan = scan_paths(test_dir.parent, recursive=False)
    erase_targets(
        scan, algo=AlgoType.SINGLE, rounds=1,
        operator="smoke", confirm_token=scan.confirm_token,
    )
    records = load_records()
    result = verify_records(records)
    assert result.valid, result.detail


def test_whitelist_rejects_outside():
    with pytest.raises(PermissionError):
        scan_paths("C:\\Windows", recursive=False)


def test_export_records(test_dir, tmp_path):
    scan = scan_paths(test_dir.parent, recursive=False)
    erase_targets(
        scan, algo=AlgoType.SINGLE, rounds=1,
        operator="smoke", confirm_token=scan.confirm_token,
    )
    out = tmp_path / "records.json"
    run_export("json", out)
    assert out.exists()
    data = json.loads(out.read_text(encoding="utf-8"))
    assert isinstance(data, list)
