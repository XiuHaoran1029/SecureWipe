"""哈希链算法 —— 语义由 A 在 interfaces.md §3 定稿，成员 C 负责完善。

record_hash = SHA-256( canonical_json(payload) ‖ prev_hash )
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from app.config import load_config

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
    path = record_file or load_config().destroy_record_file
    if not path.exists():
        return GENESIS
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not raw:
        return GENESIS
    return raw[-1]["record_hash"]
