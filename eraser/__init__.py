"""擦除引擎 —— 成员 B 负责实现。

真实实现流程（interfaces.md §4.1）：
    计算 sha256_before → 分块覆写（每遍 flush + os.fsync）→ 删除文件条目

算法实现见 algorithms.py：
    single   = 单遍随机覆写
    dod3     = 三遍 0x00 → 随机 → 0xFF
    random_n = N 遍随机覆写（N 由 rounds 指定）

异常约定：所有异常封装进 EraseResult(error=...)，不向调用方抛出。
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path
from typing import Callable

from app.models import AlgoType, EraseResult

from .algorithms import overwrite_dod3, overwrite_random_n, overwrite_single

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_CONFIG_PATH = _PROJECT_ROOT / "config.json"
_DEFAULT_CHUNK_SIZE = 1024 * 1024  # 1MB

# 各算法固定遍数；random_n 由 rounds 决定
_FIXED_ROUNDS = {AlgoType.SINGLE: 1, AlgoType.DOD3: 3}


def supported_algorithms() -> dict[str, str]:
    """返回可用算法及中文说明，供 CLI/GUI 展示。"""
    return {
        "single": "单遍随机字节覆写",
        "dod3": "三遍覆写（0x00 → 随机 → 0xFF）",
        "random_n": "N 遍随机覆写（rounds 指定 N）",
    }


def _overwrite_chunk_size() -> int:
    """从 config.json 读取覆写块大小，缺失或非法时退回 1MB。"""
    try:
        with open(_CONFIG_PATH, "r", encoding="utf-8") as f:
            size = int(json.load(f).get("overwrite_chunk_size", _DEFAULT_CHUNK_SIZE))
        return size if size > 0 else _DEFAULT_CHUNK_SIZE
    except (OSError, ValueError, TypeError):
        return _DEFAULT_CHUNK_SIZE


def _effective_rounds(algo: AlgoType, rounds: int) -> int:
    """实际覆写遍数：single=1, dod3=3, random_n=max(1, rounds)。"""
    if algo in _FIXED_ROUNDS:
        return _FIXED_ROUNDS[algo]
    return max(1, int(rounds))


def _sha256_file(p: Path, chunk_size: int) -> str:
    """分块计算文件 SHA-256（hex 小写），避免大文件整体载入内存。"""
    digest = hashlib.sha256()
    with open(p, "rb") as f:
        for block in iter(lambda: f.read(chunk_size), b""):
            digest.update(block)
    return digest.hexdigest()


class _ProgressSink:
    """文件写入代理：按已写入字节/总字节上报进度，其余属性透传给真实文件对象。"""

    def __init__(
        self,
        fh,
        total_bytes: int,
        on_progress: Callable[[float], None] | None,
    ) -> None:
        self._fh = fh
        self._total = total_bytes
        self._done = 0
        self._on_progress = on_progress

    def write(self, data) -> int:
        written = self._fh.write(data)
        self._done += len(data)
        if self._on_progress and self._total > 0:
            self._on_progress(min(1.0, self._done / self._total))
        return written

    def __getattr__(self, name):
        return getattr(self._fh, name)


def erase_file(
    path: str | Path,
    algo: AlgoType = AlgoType.DOD3,
    rounds: int = 3,
    on_progress: Callable[[float], None] | None = None,
) -> EraseResult:
    """对单个文件执行安全擦除。

    实现要求（interfaces.md §4.1）：
    1. 覆写前计算 sha256_before；
    2. 按 algo/rounds 多轮覆写，每轮 flush + os.fsync；
    3. 覆写完成后 os.remove 删除文件；
    4. 异常封装进 EraseResult(error=...)，不向调用方抛出。
    """
    p = Path(path)
    start = time.perf_counter()

    try:
        algo_enum = algo if isinstance(algo, AlgoType) else AlgoType(algo)
    except ValueError:
        return EraseResult(
            path=str(p), algo=AlgoType.DOD3, rounds=int(rounds),
            sha256_before="", size_bytes=0,
            elapsed_ms=0, success=False, error=f"不支持的算法: {algo}",
        )

    effective_rounds = _effective_rounds(algo_enum, rounds)
    sha256_before = ""
    size_bytes = 0

    try:
        if not p.is_file():
            raise FileNotFoundError(f"文件不存在或不是普通文件: {p}")

        chunk_size = _overwrite_chunk_size()
        size_bytes = p.stat().st_size
        sha256_before = _sha256_file(p, chunk_size)

        if on_progress:
            on_progress(0.0)

        with open(p, "r+b") as raw_fh:
            sink = _ProgressSink(raw_fh, size_bytes * effective_rounds, on_progress)
            if algo_enum is AlgoType.SINGLE:
                overwrite_single(sink, size_bytes, chunk_size)
            elif algo_enum is AlgoType.DOD3:
                overwrite_dod3(sink, size_bytes, chunk_size)
            else:
                overwrite_random_n(sink, size_bytes, chunk_size, effective_rounds)

        # 覆写完毕，删除文件条目（不保留可读内容）
        os.remove(p)
        if on_progress:
            on_progress(1.0)

        return EraseResult(
            path=str(p), algo=algo_enum, rounds=effective_rounds,
            sha256_before=sha256_before, size_bytes=size_bytes,
            elapsed_ms=int((time.perf_counter() - start) * 1000),
            success=True, error=None,
        )
    except Exception as e:  # 任何异常都封装返回，不向调用方抛出
        return EraseResult(
            path=str(p), algo=algo_enum, rounds=effective_rounds,
            sha256_before=sha256_before, size_bytes=size_bytes,
            elapsed_ms=int((time.perf_counter() - start) * 1000),
            success=False, error=f"{type(e).__name__}: {e}",
        )
