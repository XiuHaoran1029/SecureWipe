"""成员 B：擦除引擎单元测试（任务指南 T-A1 ~ T-A6）。

全部用例使用 pytest 临时目录，不触碰 samples/ 与 data/ 中的真实文件。
"""

from __future__ import annotations

import hashlib
import time

import pytest

from app.models import AlgoType
from eraser import erase_file, supported_algorithms
from eraser import algorithms as algo_mod


def _make_file(tmp_path, name: str, data: bytes):
    p = tmp_path / name
    p.write_bytes(data)
    return p


# ---------------- T-A1：小文本文件单遍擦除 ----------------

def test_single_pass_text_file(tmp_path):
    content = b"TOP SECRET: course project data\n" * 10
    p = _make_file(tmp_path, "secret.txt", content)
    expected_sha = hashlib.sha256(content).hexdigest()

    result = erase_file(p, algo=AlgoType.SINGLE, rounds=1)

    assert result.success is True
    assert result.error is None
    assert not p.exists()
    assert result.sha256_before == expected_sha
    assert result.size_bytes == len(content)
    assert result.rounds == 1


# ---------------- T-A2：三遍 dod3 ----------------

def test_dod3_erase(tmp_path):
    p = _make_file(tmp_path, "dod3.bin", b"A" * 4096)

    result = erase_file(p, algo=AlgoType.DOD3, rounds=3)

    assert result.success is True
    assert result.rounds == 3
    assert not p.exists()
    # dod3 忽略调用方传入的错误遍数，固定为 3 遍
    assert result.sha256_before != ""


# ---------------- T-A3：N 遍随机 ----------------

def test_random_n_erase(tmp_path):
    p = _make_file(tmp_path, "rand5.bin", b"B" * 2048)

    result = erase_file(p, algo=AlgoType.RANDOM_N, rounds=5)

    assert result.success is True
    assert result.rounds == 5
    assert not p.exists()


# ---------------- T-A4：文件不存在 ----------------

def test_missing_file_returns_error(tmp_path):
    missing = tmp_path / "not-exists.txt"

    result = erase_file(missing)

    assert result.success is False
    assert result.error  # 有可读错误信息
    assert "不存在" in result.error


def test_directory_returns_error(tmp_path):
    d = tmp_path / "adir"
    d.mkdir()

    result = erase_file(d)

    assert result.success is False
    assert result.error


# ---------------- T-A5：1MB 性能门槛 ----------------

def test_1mb_erase_under_5_seconds(tmp_path):
    p = _make_file(tmp_path, "big.bin", b"X" * (1024 * 1024))

    start = time.perf_counter()
    result = erase_file(p, algo=AlgoType.DOD3, rounds=3)
    wall_ms = (time.perf_counter() - start) * 1000

    assert result.success is True
    assert wall_ms < 5000
    assert result.elapsed_ms < 5000


# ---------------- T-A6：擦除后不可读取 ----------------

def test_file_unreadable_after_erase(tmp_path):
    p = _make_file(tmp_path, "gone.txt", b"delete me")

    result = erase_file(p, algo=AlgoType.SINGLE)
    assert result.success is True

    with pytest.raises(FileNotFoundError):
        p.read_bytes()


# ---------------- 算法实现细节 ---------------

def test_overwrite_single_changes_content(tmp_path):
    p = _make_file(tmp_path, "algo_single.bin", b"\x00" * 4096)
    with open(p, "r+b") as fh:
        algo_mod.overwrite_single(fh, 4096, 1024)

    data = p.read_bytes()
    assert len(data) == 4096
    assert data != b"\x00" * 4096  # 已被随机字节覆盖


def test_overwrite_dod3_ends_with_ff(tmp_path):
    p = _make_file(tmp_path, "algo_dod3.bin", b"Z" * 4096)
    with open(p, "r+b") as fh:
        algo_mod.overwrite_dod3(fh, 4096, 1024)

    data = p.read_bytes()
    assert len(data) == 4096
    assert data == b"\xff" * 4096  # 第三遍 0xFF 全覆盖


def test_overwrite_random_n_keeps_size(tmp_path):
    p = _make_file(tmp_path, "algo_rand.bin", b"Q" * 3000)
    with open(p, "r+b") as fh:
        algo_mod.overwrite_random_n(fh, 3000, 512, 4)

    data = p.read_bytes()
    assert len(data) == 3000
    assert data != b"Q" * 3000


def test_each_pass_flushes_and_fsyncs(tmp_path, monkeypatch):
    """每遍覆写结束都要 flush + os.fsync（dod3 应恰好 3 次）。"""
    calls = {"fsync": 0, "flush": 0}
    real_fsync = algo_mod.os.fsync

    def counting_fsync(fd):
        calls["fsync"] += 1
        return real_fsync(fd)

    monkeypatch.setattr(algo_mod.os, "fsync", counting_fsync)

    p = _make_file(tmp_path, "sync.bin", b"S" * 1024)
    with open(p, "r+b") as fh:
        algo_mod.overwrite_dod3(fh, 1024, 256)

    assert calls["fsync"] == 3


def test_valueerror_on_zero_size_is_not_raised(tmp_path):
    """空文件也应正常擦除并被删除，不抛异常。"""
    p = _make_file(tmp_path, "empty.txt", b"")

    result = erase_file(p, algo=AlgoType.DOD3)

    assert result.success is True
    assert result.size_bytes == 0
    assert not p.exists()


def test_progress_callback_reports_full_range(tmp_path):
    p = _make_file(tmp_path, "progress.bin", b"P" * (256 * 1024))
    seen: list[float] = []

    result = erase_file(p, algo=AlgoType.DOD3, on_progress=seen.append)

    assert result.success is True
    assert seen, "应至少回调一次"
    assert seen[0] == 0.0
    assert seen[-1] == 1.0
    assert all(0.0 <= v <= 1.0 for v in seen)
    assert seen == sorted(seen)  # 进度单调不减


# ---------------- 其他 ----------------

def test_supported_algorithms_contract():
    algos = supported_algorithms()
    assert set(algos) == {"single", "dod3", "random_n"}
    assert all(isinstance(v, str) and v for v in algos.values())
