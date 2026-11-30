"""擦除引擎 —— 成员 B 负责实现。

当前为 MOCK 实现：不真正覆写磁盘，仅模拟返回 EraseResult，
供成员 A 在 B 交付前跑通 CLI 全流程。

>>> 成员 B 请替换 erase_file 的函数体，保留函数签名不变。
>>> 算法实现在 algorithms.py 中完成。
"""

from __future__ import annotations

import hashlib
import time
from pathlib import Path
from typing import Callable

from app.models import AlgoType, EraseResult

# 成员 B：在此导入你的算法实现
# from .algorithms import overwrite_single, overwrite_dod3, overwrite_random_n


def supported_algorithms() -> dict[str, str]:
    """返回可用算法及中文说明，供 CLI/GUI 展示。"""
    return {
        "single": "单遍随机字节覆写",
        "dod3": "三遍覆写（0x00 → 随机 → 0xFF）",
        "random_n": "N 遍随机覆写（rounds 指定 N）",
    }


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
    # ==================== MOCK 实现（成员 B 替换以下全部） ====================
    p = Path(path)
    start = time.perf_counter()

    if not p.is_file():
        return EraseResult(
            path=str(p), algo=algo, rounds=rounds,
            sha256_before="", size_bytes=0,
            elapsed_ms=0, success=False, error=f"文件不存在: {p}",
        )

    try:
        data = p.read_bytes()
        sha256_before = hashlib.sha256(data).hexdigest()
        size_bytes = len(data)
    except OSError as e:
        return EraseResult(
            path=str(p), algo=algo, rounds=rounds,
            sha256_before="", size_bytes=0,
            elapsed_ms=0, success=False, error=f"读取失败: {e}",
        )

    if on_progress:
        on_progress(0.5)
    # MOCK：不触碰磁盘，不删除文件
    if on_progress:
        on_progress(1.0)

    elapsed_ms = int((time.perf_counter() - start) * 1000)
    return EraseResult(
        path=str(p), algo=algo, rounds=rounds,
        sha256_before=sha256_before, size_bytes=size_bytes,
        elapsed_ms=elapsed_ms, success=True, error=None,
    )
    # ==================== MOCK 结束 ====================
