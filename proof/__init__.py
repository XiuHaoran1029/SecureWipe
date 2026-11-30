"""销毁证明 —— 成员 C 负责实现。

当前为 MOCK 实现：哈希链算法已按 interfaces.md §3 实现（A 定稿语义），
但记录库持久化、CSV 导出、签名为简化版。

>>> 成员 C 请完善：持久化到 destroy_record_file、CSV 导出、可选密钥签名。
>>> 保留 create_record / load_records / verify_records / export_records 签名不变。
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

from app.config import load_config
from app.models import DestroyRecord, EraseResult, VerifyResult

from .hashchain import compute_record_hash, load_last_hash

# 记录库格式：JSON 数组，追加到文件末尾（成员 C 可改为 JSONL 或 SQLite）
GENESIS = "GENESIS"


def create_record(erase_result: EraseResult, operator: str) -> DestroyRecord:
    """生成销毁记录，自动衔接前序哈希并写入记录库。"""
    cfg = load_config()
    record_file = cfg.destroy_record_file
    record_file.parent.mkdir(parents=True, exist_ok=True)

    records = load_records(record_file)
    prev_hash = records[-1].record_hash if records else GENESIS

    from datetime import datetime

    timestamp = datetime.now().astimezone().isoformat(timespec="seconds")
    payload = {
        **erase_result.model_dump(mode="json"),
        "timestamp": timestamp,
        "operator": operator,
    }
    record_hash = compute_record_hash(payload, prev_hash)

    record = DestroyRecord(
        file=erase_result,
        timestamp=timestamp,
        operator=operator,
        prev_hash=prev_hash,
        record_hash=record_hash,
        signature=None,  # 成员 C：可选本机密钥签名
    )

    # 持久化（简单 JSON 数组；成员 C 可改 JSONL 提升追加效率）
    records.append(record)
    record_file.write_text(
        json.dumps([r.model_dump(mode="json") for r in records], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return record


def load_records(record_file: str | Path | None = None) -> list[DestroyRecord]:
    """读取全部销毁记录。"""
    path = Path(record_file) if record_file else load_config().destroy_record_file
    if not path.exists():
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [DestroyRecord.model_validate(item) for item in raw]


def verify_records(records: list[DestroyRecord]) -> VerifyResult:
    """校验哈希链：逐条重算 record_hash 并核对 prev_hash 链。"""
    if not records:
        return VerifyResult(valid=True, total=0, broken_at=None, detail="无记录")

    prev_hash = GENESIS
    for i, rec in enumerate(records):
        if rec.prev_hash != prev_hash:
            return VerifyResult(
                valid=False, total=len(records), broken_at=i,
                detail=f"第 {i} 条记录 prev_hash 断链",
            )
        payload = {
            **rec.file.model_dump(mode="json"),
            "timestamp": rec.timestamp,
            "operator": rec.operator,
        }
        expected = compute_record_hash(payload, rec.prev_hash)
        if expected != rec.record_hash:
            return VerifyResult(
                valid=False, total=len(records), broken_at=i,
                detail=f"第 {i} 条记录 record_hash 不匹配（疑似篡改）",
            )
        prev_hash = rec.record_hash

    return VerifyResult(valid=True, total=len(records), broken_at=None, detail="哈希链完整")


def export_records(records: list[DestroyRecord], fmt: str, output: Path) -> Path:
    """导出为 json 或 csv。"""
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)

    if fmt == "json":
        output.write_text(
            json.dumps([r.model_dump(mode="json") for r in records], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    elif fmt == "csv":
        fieldnames = [
            "path", "algo", "rounds", "sha256_before", "size_bytes",
            "elapsed_ms", "success", "error", "timestamp", "operator",
            "prev_hash", "record_hash", "signature",
        ]
        with open(output, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for r in records:
                row = {
                    "path": r.file.path,
                    "algo": r.file.algo.value,
                    "rounds": r.file.rounds,
                    "sha256_before": r.file.sha256_before,
                    "size_bytes": r.file.size_bytes,
                    "elapsed_ms": r.file.elapsed_ms,
                    "success": r.file.success,
                    "error": r.file.error or "",
                    "timestamp": r.timestamp,
                    "operator": r.operator,
                    "prev_hash": r.prev_hash,
                    "record_hash": r.record_hash,
                    "signature": r.signature or "",
                }
                writer.writerow(row)
    else:
        raise ValueError(f"不支持的导出格式: {fmt}（可选 json / csv）")

    return output
