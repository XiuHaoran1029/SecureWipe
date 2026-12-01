"""A 的集成冒烟测试：验证 CLI 全流程可跑通。

运行：pytest tests/test_smoke.py -v
注意：测试在白名单内的独立目录 data/testdata/_smoke/ 中进行，
不会触碰 samples/ 下的演示数据（P6 修复）。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.models import AlgoType
from app.orchestrator import erase_targets, run_export, run_verify, scan_paths
from proof import load_records, verify_records

# 白名单内的独立测试目录（config.json whitelist_roots 含 ./data/testdata）
SMOKE_DIR = Path(__file__).resolve().parent.parent / "data" / "testdata" / "_smoke"


@pytest.fixture()
def test_dir():
    """在独立测试目录中创建测试文件，测试后清理目录。"""
    SMOKE_DIR.mkdir(parents=True, exist_ok=True)
    f = SMOKE_DIR / "smoke_test.txt"
    f.write_text("smoke test content", encoding="utf-8")
    yield f
    # 清理：只删本测试目录，不碰 samples/
    if SMOKE_DIR.exists():
        for child in SMOKE_DIR.iterdir():
            child.unlink(missing_ok=True)
        SMOKE_DIR.rmdir()


def test_scan_and_token(test_dir):
    result = scan_paths(SMOKE_DIR, recursive=False)
    assert result.confirm_token
    assert any(item.path == str(test_dir) for item in result.files)


def test_erase_mock_flow(test_dir):
    scan = scan_paths(SMOKE_DIR, recursive=False)
    records = erase_targets(
        scan, algo=AlgoType.DOD3, rounds=3,
        operator="smoke", confirm_token=scan.confirm_token,
    )
    assert len(records) == 1
    rec = records[0]
    assert rec.file.path == str(test_dir)
    assert rec.file.success
    assert rec.file.sha256_before
    assert rec.prev_hash in ("GENESIS",) or len(rec.prev_hash) == 64
    assert len(rec.record_hash) == 64


def test_verify_chain(test_dir):
    scan = scan_paths(SMOKE_DIR, recursive=False)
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
    scan = scan_paths(SMOKE_DIR, recursive=False)
    erase_targets(
        scan, algo=AlgoType.SINGLE, rounds=1,
        operator="smoke", confirm_token=scan.confirm_token,
    )
    out = tmp_path / "records.json"
    run_export("json", out)
    assert out.exists()
    data = json.loads(out.read_text(encoding="utf-8"))
    assert isinstance(data, list)


def test_samples_untouched(test_dir):
    """P6 回归测试：跑冒烟测试不应影响 samples/ 目录（演示数据）。"""
    samples = Path(__file__).resolve().parent.parent / "samples"
    if samples.exists():
        before = {p.name for p in samples.iterdir()}
        scan = scan_paths(SMOKE_DIR, recursive=False)
        erase_targets(
            scan, algo=AlgoType.SINGLE, rounds=1,
            operator="smoke", confirm_token=scan.confirm_token,
        )
        after = {p.name for p in samples.iterdir()}
        assert before == after, "冒烟测试不应修改 samples/ 目录内容"
