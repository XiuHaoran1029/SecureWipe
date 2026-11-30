"""销毁证明 —— 成员 C 实现完成版。

功能（对应任务清单 C1–C4、C6）：
- C1 哈希链：hashchain.compute_record_hash，语义与 interfaces.md §3 一致；
- C2 记录库持久化：JSON 数组落盘（threading.Lock 保护并发写），重启后可加载；
- C3 导出 JSON / CSV（CSV 用 utf-8-sig，Excel 打开中文不乱码）；
- C4 篡改检测：verify_records 逐条重算 record_hash + 核对 prev_hash，返回 VerifyResult
  并用 broken_at 精确定位断链点；
- C6 可选加分：Ed25519 本机密钥签名（proof/signing.py），签名对象与哈希输入一致。

注意：本模块不得 import app.*（interfaces.md §7.2），配置读取见 proof/config.py。
"""

from __future__ import annotations

import csv
import json
import threading
from datetime import datetime
from pathlib import Path

from app.models import DestroyRecord, EraseResult, VerifyResult

from .config import record_file_path
from .hashchain import GENESIS, compute_record_hash
from .signing import sign_data, verify_signature

__all__ = [
    "GENESIS",
    "create_record",
    "load_records",
    "verify_records",
    "export_records",
    "verify_signature",
]

# 记录库格式：JSON 数组（追加即重写全文件）。多线程/多请求下用锁保护。
_RECORD_LOCK = threading.RLock()


def create_record(erase_result: EraseResult, operator: str) -> DestroyRecord:
    """生成销毁记录，自动衔接前序哈希并写入记录库。"""
    record_file = record_file_path()

    with _RECORD_LOCK:
        record_file.parent.mkdir(parents=True, exist_ok=True)
        records = load_records(record_file)
        prev_hash = records[-1].record_hash if records else GENESIS

        timestamp = datetime.now().astimezone().isoformat(timespec="seconds")
        payload = {
            **erase_result.model_dump(mode="json"),
            "timestamp": timestamp,
            "operator": operator,
        }
        record_hash = compute_record_hash(payload, prev_hash)
        signature = sign_data(_hash_input(payload, prev_hash))  # 可选：本机密钥签名

        record = DestroyRecord(
            file=erase_result,
            timestamp=timestamp,
            operator=operator,
            prev_hash=prev_hash,
            record_hash=record_hash,
            signature=signature,
        )

        records.append(record)
        record_file.write_text(
            json.dumps(
                [r.model_dump(mode="json") for r in records],
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
    return record


def _hash_input(payload: dict, prev_hash: str) -> str:
    """签名对象 = 哈希输入 = canonical_json(payload) + prev_hash。"""
    from .hashchain import canonical_json

    return canonical_json(payload) + prev_hash


def load_records(record_file: str | Path | None = None) -> list[DestroyRecord]:
    """读取全部销毁记录（默认读 config 中的 destroy_record_file）。"""
    path = Path(record_file) if record_file else record_file_path()
    if not path.exists():
        return []
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    return [DestroyRecord.model_validate(item) for item in raw]


def verify_records(records: list[DestroyRecord]) -> VerifyResult:
    """校验哈希链：逐条重算 record_hash 并核对 prev_hash 链，断链用 broken_at 定位。"""
    if not records:
        return VerifyResult(valid=True, total=0, broken_at=None, detail="无记录")

    prev_hash = GENESIS
    for i, rec in enumerate(records):
        if rec.prev_hash != prev_hash:
            return VerifyResult(
                valid=False,
                total=len(records),
                broken_at=i,
                detail=f"第 {i} 条记录 prev_hash 断链（期望 {prev_hash[:16]}…，实际 {rec.prev_hash[:16]}…）",
            )
        payload = {
            **rec.file.model_dump(mode="json"),
            "timestamp": rec.timestamp,
            "operator": rec.operator,
        }
        expected = compute_record_hash(payload, rec.prev_hash)
        if expected != rec.record_hash:
            return VerifyResult(
                valid=False,
                total=len(records),
                broken_at=i,
                detail=f"第 {i} 条记录 record_hash 不匹配（疑似篡改）",
            )
        prev_hash = rec.record_hash

    return VerifyResult(valid=True, total=len(records), broken_at=None, detail="哈希链完整")


def export_records(records: list[DestroyRecord], fmt: str, output: Path) -> Path:
    """导出为 json 或 csv，返回输出文件路径。"""
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)

    if fmt == "json":
        output.write_text(
            json.dumps(
                [r.model_dump(mode="json") for r in records],
                ensure_ascii=False,
                indent=2,
            ),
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
                writer.writerow({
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
                })
    else:
        raise ValueError(f"不支持的导出格式: {fmt}（可选 json / csv）")

    return output
