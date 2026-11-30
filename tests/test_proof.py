"""销毁证明单元测试 —— 成员 C，覆盖任务指南 C-T1 ~ C-T6。

运行：pytest tests/test_proof.py -v
用模拟 EraseResult 造数据，无需真实擦除（见任务指南「独立自测方法」）。
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from app.models import AlgoType, EraseResult
from proof import (
    create_record,
    export_records,
    load_records,
    verify_records,
    verify_signature,
)


def _fake_erase(path: str = "samples/X.txt", sha: str = "ab" * 32) -> EraseResult:
    return EraseResult(
        path=path, algo=AlgoType.SINGLE, rounds=1,
        sha256_before=sha, size_bytes=10, elapsed_ms=5,
        success=True, error=None,
    )


@pytest.fixture()
def isolated_config(tmp_path, monkeypatch):
    """把配置指到临时目录，测试数据不污染真实 data/。"""
    cfg = tmp_path / "config.json"
    cfg.write_text(json.dumps({
        "data_dir": str(tmp_path / "data"),
        "destroy_record_file": str(tmp_path / "data" / "destroy_records.json"),
        "audit_log_file": str(tmp_path / "data" / "audit.log"),
    }, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setenv("SECUREWIPE_CONFIG", str(cfg))
    return tmp_path


# ---------- C-T1：生成记录 → record_hash 为 64 位 hex ----------
def test_t1_record_hash_is_64hex(isolated_config):
    rec = create_record(_fake_erase(), operator="C")
    assert len(rec.record_hash) == 64
    assert all(c in "0123456789abcdef" for c in rec.record_hash)
    assert rec.prev_hash == "GENESIS"  # 首条记录


# ---------- C-T2：多条记录 prev_hash 正确衔接 ----------
def test_t2_chain_links(isolated_config):
    r1 = create_record(_fake_erase("a.txt"), operator="C")
    r2 = create_record(_fake_erase("b.txt"), operator="C")
    r3 = create_record(_fake_erase("c.txt"), operator="C")
    assert r2.prev_hash == r1.record_hash
    assert r3.prev_hash == r2.record_hash


# ---------- 持久化：重启后（重新 load）记录仍在 ----------
def test_persistence(isolated_config):
    create_record(_fake_erase("a.txt"), operator="C")
    create_record(_fake_erase("b.txt"), operator="C")
    records = load_records()  # 模拟重启后重新读取
    assert len(records) == 2
    assert records[0].file.path.endswith("a.txt")


# ---------- C-T3：篡改第 2 条的 sha256_before → broken_at=1 ----------
def test_t3_tamper_detect_locates(isolated_config):
    create_record(_fake_erase("a.txt"), operator="C")
    create_record(_fake_erase("b.txt"), operator="C")
    records = load_records()
    # 篡改第 2 条（下标 1）的擦除前哈希
    tampered = records[1].file.model_copy(update={"sha256_before": "ff" * 32})
    records[1] = records[1].model_copy(update={"file": tampered})

    result = verify_records(records)
    assert result.valid is False
    assert result.broken_at == 1
    assert "篡改" in result.detail


# ---------- C-T4：删除中间一条 → prev_hash 断链被检出 ----------
def test_t4_delete_middle_detects(isolated_config):
    create_record(_fake_erase("a.txt"), operator="C")
    create_record(_fake_erase("b.txt"), operator="C")
    create_record(_fake_erase("c.txt"), operator="C")
    records = load_records()
    del records[1]  # 删除中间一条

    result = verify_records(records)
    assert result.valid is False
    assert result.broken_at == 1  # 第 2 条（原第 3 条）的 prev_hash 对不上
    assert "断链" in result.detail


# ---------- C-T5：导出 CSV 含表头且行数 = 记录数 ----------
def test_t5_export_csv(isolated_config, tmp_path):
    for name in ("a.txt", "b.txt", "c.txt"):
        create_record(_fake_erase(name), operator="C")
    records = load_records()

    out = tmp_path / "out" / "records.csv"
    export_records(records, "csv", out)
    assert out.exists()

    with open(out, "r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    assert rows[0][0] == "path"            # 表头
    assert len(rows) - 1 == len(records)   # 行数 = 记录数


def test_export_json(isolated_config, tmp_path):
    create_record(_fake_erase("a.txt"), operator="C")
    out = export_records(load_records(), "json", tmp_path / "r.json")
    data = json.loads(out.read_text(encoding="utf-8"))
    assert len(data) == 1


def test_export_unknown_fmt_raises(isolated_config, tmp_path):
    with pytest.raises(ValueError):
        export_records(load_records(), "xml", tmp_path / "r.xml")


# ---------- C-T6：（签名）篡改后签名验证失败 ----------
def test_t6_signature_verify(isolated_config):
    rec = create_record(_fake_erase("a.txt"), operator="C")
    if rec.signature is None:
        pytest.skip("cryptography 不可用，签名功能降级")

    # 未篡改：验真通过
    assert verify_signature(rec) is True

    # 篡改 operator 后签名失效
    tampered = rec.model_copy(update={"operator": "attacker"})
    assert verify_signature(tampered) is False

    # 未签名的记录验真不通过
    unsigned = rec.model_copy(update={"signature": None})
    assert verify_signature(unsigned) is False


# ---------- 空库校验 ----------
def test_verify_empty(isolated_config):
    result = verify_records(load_records())
    assert result.valid and result.total == 0 and result.broken_at is None


# ---------- 并发安全：多线程 create_record 链条仍完整 ----------
def test_concurrent_create_chain_intact(isolated_config):
    import concurrent.futures

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(
            lambda i: create_record(_fake_erase(f"f{i}.txt"), operator="C"),
            range(16),
        ))
    result = verify_records(load_records())
    assert result.valid, result.detail
    assert result.total == 16
