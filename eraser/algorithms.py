"""擦除算法实现 —— 成员 B 负责。

实现三类覆写算法（interfaces.md §4.1 / 任务说明书 §6.1）：
- 算法 A（single）  ：单遍随机字节覆写
- 算法 B（dod3）    ：三遍 0x00 → 随机 → 0xFF
- 算法 C（random_n）：N 遍随机覆写

公共要求：
1. 分块写入，块大小取 config.overwrite_chunk_size（默认 1MB）；
2. 每遍覆写结束后 fh.flush() + os.fsync(fh.fileno())；
3. 使用 secrets.token_bytes 或 os.urandom 生成随机字节（不可用 random）；
4. 函数只做覆写，不管删除文件（删除统一由 erase_file 处理）。
"""

from __future__ import annotations

import os
import secrets
from typing import Callable

# 单块写入模式：给定块长度，返回该块要写入的字节
_ChunkSource = Callable[[int], bytes]


def random_bytes(n: int) -> bytes:
    """安全随机字节（成员 B 在算法中使用）。"""
    return secrets.token_bytes(n)


def _zero_chunk(n: int) -> bytes:
    return b"\x00" * n


def _ff_chunk(n: int) -> bytes:
    return b"\xff" * n


def _overwrite_pass(fh, size: int, chunk_size: int, source: _ChunkSource) -> None:
    """执行一遍覆写：从文件头开始逐块写入，最后 flush + fsync。"""
    chunk_size = max(1, int(chunk_size))
    fh.seek(0)
    remaining = int(size)
    while remaining > 0:
        n = min(chunk_size, remaining)
        fh.write(source(n))
        remaining -= n
    # 每遍落盘：先刷 Python 缓冲，再强制操作系统把数据写到磁盘
    fh.flush()
    os.fsync(fh.fileno())


def overwrite_single(fh, size: int, chunk_size: int) -> None:
    """算法 A：单遍随机覆写。"""
    _overwrite_pass(fh, size, chunk_size, random_bytes)


def overwrite_dod3(fh, size: int, chunk_size: int) -> None:
    """算法 B：三遍覆写 0x00 → 随机 → 0xFF。"""
    for source in (_zero_chunk, random_bytes, _ff_chunk):
        _overwrite_pass(fh, size, chunk_size, source)


def overwrite_random_n(fh, size: int, chunk_size: int, n: int) -> None:
    """算法 C：N 遍随机覆写。"""
    for _ in range(max(1, int(n))):
        _overwrite_pass(fh, size, chunk_size, random_bytes)
