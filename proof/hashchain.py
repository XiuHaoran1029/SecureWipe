"""哈希链算法 —— 语义由 A 在 interfaces.md §3 定稿，成员 C 校对实现。

record_hash = SHA-256( canonical_json(payload) ‖ prev_hash )

校对结论（成员 C）：
- canonical_json: sort_keys + ensure_ascii=False + 紧凑分隔符 ✓ 与 §3 一致
- 拼接顺序: canonical_json(payload) 字符串在前，prev_hash 直接字符串拼接在后，整体 utf-8 编码 ✓
- payload 不含 prev_hash / record_hash / signature ✓
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .config import record_file_path

GENESIS = "GENESIS"


def canonical_json(payload: dict) -> str:
    """规范化 JSON 序列化：sort_keys + 紧凑分隔符 + 非 ASCII 保留。"""
    return json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def compute_record_hash(payload: dict, prev_hash: str) -> str:
    """计算记录哈希。

    payload 必须只包含 EraseResult 字段 + timestamp + operator，
    不含 prev_hash / record_hash / signature。
    """
    data = canonical_json(payload) + prev_hash
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def load_last_hash(record_file: Path | None = None) -> str:
    """返回记录库中最后一条记录的 record_hash，空库返回 GENESIS。"""
    path = Path(record_file) if record_file else record_file_path()
    if not path.exists():
        return GENESIS
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    if not raw:
        return GENESIS
    return raw[-1]["record_hash"]
